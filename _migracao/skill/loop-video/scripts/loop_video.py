#!/usr/bin/env python3
"""
Seamless "infinite" loops for motion-background videos ("full crossfade" method).

How it works
  L = half of the video (capped at --cap seconds). The output has L frames:
      out(t) = blend( src(L+t)  ->  src(t) ),  weight w = smoothstep((t+0.5)/L)
  At t=0 the output is ~src(L); at the end it is ~src(L-1). So the end flows
  straight into the start, and the transition is spread over the whole loop:
  there is no "moment" where the change shows.
  The blend preserves contrast: low frequencies are mixed linearly and high
  frequencies with cos/sin weights (constant energy), which avoids the
  washed-out, double-exposure look of a plain crossfade.

Usage
  python loop_video.py                         # processes every video in ./para-processar
  python loop_video.py PASTA                   # processes every video in PASTA/para-processar
  python loop_video.py arquivo.mp4 [...]       # specific files
  Options: --cap 20  --jobs 3  --crf 16  --out loop  --no-move
           --trecho ARQ=INI-FIM                # use only that stretch of ARQ (seconds), e.g. galaxy.mov=0-5
           --check ARQ_LOOP.mp4 [...]          # only measures the seam of existing loops
           --entrada para-processar            # input subfolder of the project (folder mode)
           --check PASTA                       # measures the seam of every video in PASTA/para-processar
                                               # (shows which ones already loop and need nothing)
  Join:    python loop_video.py --join PASTA   # every video in para-processar/, natural order (1, 2, 10)
           python loop_video.py --join a.mp4 b.mp4   # these files, in this order
           --fade 1.5 (dissolve length, s)  --join-out unidos
           --palette REF.mp4  (loop mode) paint the loops with REF's palette, same method as below
           --match-color [N]  paint the other videos with video N's palette (default: the last),
                              via a gradient-map 3D LUT; output named <a>+<b>-UNIDO-COR.mp4
           Output: unidos/<a>+<b>-UNIDO.mp4, size/fps of the first video, same blend as the
           loops, no audio. Folder mode moves the originals to para-processar/<date and time>/ (unless --no-move).

Telão:   python loop_video.py --telao cruz.mp4 --obj-box 0,0,1650,2160 --bg-box 1560,0,3840,2160
           [--canvas 2432x1080 --center 1670 --obj-height 540 --obj-pos X,Y --obj-time 1 --palette REF]
           [--preview]   cuts a neutral/dark object (cross, silhouette) out of a colored sky, puts a
           static copy of it on the canvas over the moving background and loops the result:
           loop/<name>-TELAO-LOOP.mp4. --preview only writes loop/<name>-TELAO-previa.png.

Folder layout (batch mode): para-processar/ = videos to process; loop/ = <name>-LOOP.mp4;
para-processar/<AAAA-MM-DD_HHhMM>/ = originals moved in after success, one folder per run
(loop/ sits beside para-processar/). originals/ is only for older runs and for --telao.
If the project has no para-processar/ yet, it is created empty and nothing is processed.
Needs ffmpeg/ffprobe on PATH, plus numpy. Output: H.264 yuv420p at the source
resolution and fps, without audio.
"""
import argparse, json, os, re, shutil, subprocess, sys
from datetime import datetime
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import numpy as np

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def probe(src):
    p = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=width,height,r_frame_rate,nb_read_packets", "-of", "json", src],
        capture_output=True, text=True, check=True).stdout)["streams"][0]
    n, d = map(int, p["r_frame_rate"].split("/"))
    return p["width"], p["height"], p["r_frame_rate"], n / d, int(p["nb_read_packets"])


def _up(n, m):
    x = (np.arange(n) + .5) * m / n - .5
    i = np.clip(np.floor(x).astype(int), 0, m - 1); j = np.clip(i + 1, 0, m - 1); f = np.clip(x - i, 0, 1)
    M = np.zeros((n, m), np.float32); M[np.arange(n), i] += 1 - f; M[np.arange(n), j] += f
    return M


def make_mixer(W, H):
    """Returns mix(frm, to, x): contrast-preserving blend, x in 0..1 (smoothstep applied)."""
    sh, sw = max(H // 40, 1), max(W // 40, 1)
    ih = np.linspace(0, H, sh + 1).astype(int)[:-1]; iw = np.linspace(0, W, sw + 1).astype(int)[:-1]
    ch = np.diff(np.append(ih, H)); cw = np.diff(np.append(iw, W)); Uh, Uw = _up(H, sh), _up(W, sw)

    def low(img):  # passa-baixa: média em blocos de ~40px + interpolação bilinear
        s = np.add.reduceat(np.add.reduceat(img, ih, 0), iw, 1) / (ch[:, None, None] * cw[None, :, None])
        return np.einsum('hi,ijc,wj->hwc', Uh, s, Uw, optimize=True)

    def mix(frm, to, x):
        w = x * x * (3 - 2 * x); th = w * np.pi / 2
        lf, lt = low(frm), low(to)
        o = (1 - w) * lf + w * lt + np.cos(th) * (frm - lf) + np.sin(th) * (to - lt)
        return np.clip(o + 0.5, 0, 255).astype(np.uint8)
    return mix


def encoder(tmp, W, H, rate, crf):
    return subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", rate, "-i", "-", "-c:v", "libx264", "-preset", "slow",
                             "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp],
                            stdin=subprocess.PIPE)


def make_loop(src, out, cap=20.0, crf=16, log=print, cube=None, start=0.0, end=None):
    """cube: name of a .cube LUT inside the output folder, applied to every frame (palette).
    start/end (seconds): use only this stretch of the source (e.g. the part before it speeds up)."""
    W, H, rate, fps, N = probe(src)
    s0 = max(0, int(round(start * fps)))
    e0 = N if end is None else min(N, int(round(end * fps)))
    if e0 <= s0:
        raise RuntimeError(f"trecho vazio ({start}-{end} s)")
    L = min((e0 - s0 - 2) // 2, int(cap * fps))
    if L < fps:  # menos de 1 s de loop: vídeo/trecho curto demais
        raise RuntimeError(f"vídeo ou trecho curto demais ({e0 - s0} quadros)")
    FS = W * H * 3
    trecho = "" if (s0 == 0 and e0 == N) else f" (trecho {s0/fps:.2f}-{e0/fps:.2f}s)"
    log(f"[início] {os.path.basename(src)}  {W}x{H} {fps:.3f}fps  {N} quadros{trecho} -> loop {L} quadros = {L/fps:.2f}s")

    outdir = os.path.dirname(os.path.abspath(out))
    os.makedirs(outdir, exist_ok=True)

    def reader(start):
        vf = f"trim=start_frame={start},setpts=PTS-STARTPTS"
        if cube:
            vf += f",format=rgb24,lut3d=file={cube}:interp=tetrahedral"
        return subprocess.Popen(["ffmpeg", "-v", "error", "-i", os.path.abspath(src), "-vf", vf, "-an",
                                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                stdout=subprocess.PIPE, bufsize=FS * 2, cwd=outdir)

    mix = make_mixer(W, H)
    tmp = out + ".part.mp4"
    A, B = reader(s0), reader(s0 + L)
    enc = encoder(tmp, W, H, rate, crf)
    try:
        for t in range(L):
            ra, rb = A.stdout.read(FS), B.stdout.read(FS)
            if len(ra) < FS or len(rb) < FS:
                raise RuntimeError(f"leitura incompleta no quadro {t}")
            a = np.frombuffer(ra, np.uint8).reshape(H, W, 3).astype(np.float32)
            b = np.frombuffer(rb, np.uint8).reshape(H, W, 3).astype(np.float32)
            enc.stdin.write(mix(b, a, (t + 0.5) / L).tobytes())
        enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError("falha no encoder ffmpeg")
    except BaseException:
        enc.kill(); A.kill(); B.kill()
        if os.path.exists(tmp): os.remove(tmp)
        raise
    A.kill(); B.kill()
    os.replace(tmp, out)
    return L / fps


_M = np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]], np.float32)
_WP = np.array([.95047, 1., 1.08883], np.float32)


def to_lab(rgb):  # sRGB 0..1 -> CIE Lab (D65)
    lin = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    xyz = lin @ _M.T / _WP
    f = np.where(xyz > .008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def to_rgb(lab):  # CIE Lab -> sRGB 0..1 (clipped)
    fy = (lab[..., 0] + 16) / 116; fx = fy + lab[..., 1] / 500; fz = fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f ** 3 > .008856, f ** 3, (f - 16 / 116) / 7.787) * _WP
    lin = np.clip(xyz @ np.linalg.inv(_M).T, 0, None)
    return np.clip(np.where(lin <= .0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - .055), 0, 1)


def palette_lut(ref_src, cube_path, size=65):
    """Gradient map from the reference video: each lightness level gets the average color (a,b)
    the reference has at that lightness; lightness itself is kept. Written as a .cube 3D LUT."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", ref_src, "-vf", "fps=2,scale=480:270", "-an",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    ref = to_lab(np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.float32) / 255)
    bins = np.linspace(0, 100, 51); ctr = (bins[:-1] + bins[1:]) / 2
    idx = np.clip(np.digitize(ref[:, 0], bins) - 1, 0, 49)
    cnt = np.bincount(idx, minlength=50); ok = cnt > 50
    if ok.sum() < 2:
        raise RuntimeError("vídeo de referência sem variação de luz suficiente para a paleta")
    ga = np.interp(ctr, ctr[ok], (np.bincount(idx, ref[:, 1], 50) / np.maximum(cnt, 1))[ok])
    gb = np.interp(ctr, ctr[ok], (np.bincount(idx, ref[:, 2], 50) / np.maximum(cnt, 1))[ok])
    g = np.linspace(0, 1, size, dtype=np.float32)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")  # .cube order: R varies fastest
    L = to_lab(np.stack([r, gg, b], -1).reshape(-1, 3))[:, 0]
    out = to_rgb(np.stack([L, np.interp(L, ctr, ga), np.interp(L, ctr, gb)], -1))
    with open(cube_path, "w") as fh:
        fh.write(f"LUT_3D_SIZE {size}\n")
        fh.write("\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in out))
        fh.write("\n")


def join_videos(srcs, out, fade=1.5, crf=16, log=print, color_ref=None):
    """Plays srcs one after another, with a contrast-preserving dissolve of `fade` s between each
    pair. Size and fps follow the first video; the others are scaled (letterboxed if needed).
    color_ref: index of a video whose palette is applied to all the others (gradient map)."""
    W, H, rate, fps, _ = probe(srcs[0])
    FS = W * H * 3
    counts = []
    for s in srcs:
        w2, h2, _, f2, n2 = probe(s)
        counts.append(int(n2 * fps / f2))  # quadros aproximados já na fps do primeiro
    F = max(1, min(int(round(fade * fps)), min(counts) // 3))
    if F < int(round(fade * fps)):
        log(f"[aviso] dissolução reduzida para {F / fps:.2f}s (há vídeo curto demais)")
    log(f"[início] união de {len(srcs)} vídeos  {W}x{H} {fps:.3f}fps  dissolução {F} quadros = {F/fps:.2f}s")

    outdir = os.path.dirname(os.path.abspath(out))
    os.makedirs(outdir, exist_ok=True)
    cube = None
    if color_ref is not None:
        cube = "_paleta_tmp.cube"  # nome simples: vai dentro do filtro do ffmpeg
        log(f"[paleta] usando as cores de {os.path.basename(srcs[color_ref])} nos outros vídeos")
        palette_lut(srcs[color_ref], os.path.join(outdir, cube))

    def reader(src, k):
        vf = (f"fps={rate},scale={W}:{H}:force_original_aspect_ratio=decrease,"
              f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1")
        if cube and k != color_ref:
            vf += f",format=rgb24,lut3d=file={cube}:interp=tetrahedral"
        # cwd = pasta da LUT, para o filtro não precisar de caminho com "C:" escapado
        return subprocess.Popen(["ffmpeg", "-v", "error", "-i", os.path.abspath(src), "-vf", vf, "-an",
                                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                stdout=subprocess.PIPE, bufsize=FS * 2, cwd=outdir)

    def frame(r):
        raw = r.stdout.read(FS)
        return np.frombuffer(raw, np.uint8).reshape(H, W, 3) if len(raw) == FS else None

    mix = make_mixer(W, H)
    tmp = out + ".part.mp4"
    enc = encoder(tmp, W, H, rate, crf)
    readers, total = [], 0
    try:
        tail = deque()  # últimos F quadros do vídeo anterior, ainda não gravados
        for k, src in enumerate(srcs):
            r = reader(src, k); readers.append(r)
            if k > 0:  # dissolve: fim do anterior -> começo deste
                for t in range(F):
                    b = frame(r)
                    if b is None:
                        raise RuntimeError(f"{os.path.basename(src)} curto demais para a dissolução")
                    a = tail.popleft()
                    enc.stdin.write(mix(a.astype(np.float32), b.astype(np.float32), (t + 0.5) / F).tobytes())
                    total += 1
            while (f := frame(r)) is not None:
                tail.append(f)
                if len(tail) > F:
                    enc.stdin.write(tail.popleft().tobytes()); total += 1
            if len(tail) < F and k < len(srcs) - 1:
                raise RuntimeError(f"{os.path.basename(src)} curto demais para a dissolução")
            r.wait()
        for f in tail:
            enc.stdin.write(f.tobytes()); total += 1
        enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError("falha no encoder ffmpeg")
    except BaseException:
        enc.kill()
        for r in readers: r.kill()
        if os.path.exists(tmp): os.remove(tmp)
        raise
    finally:
        if cube and os.path.exists(os.path.join(outdir, cube)): os.remove(os.path.join(outdir, cube))
    os.replace(tmp, out)
    return total / fps


# ---------------------------------------------------------------- modo telão ----

def _box(x, r):  # média em janela (2r+1)^2, mesmo tamanho da entrada
    c = np.pad(x, ((r + 1, r), (r + 1, r)), mode="edge").cumsum(0).cumsum(1)
    k = 2 * r + 1
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def grab_frame(src, t, W, H):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", src, "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    if len(raw) < W * H * 3:
        raise RuntimeError(f"não consegui ler o quadro em {t}s")
    return np.frombuffer(raw[:W * H * 3], np.uint8).reshape(H, W, 3).astype(np.float32)


def cut_object(f, obj_box, bg_box, log=print):
    """Recorta um objeto de cor neutra/escura (cruz, silhueta) de um fundo colorido (céu).
    Mede a direção de cor do fundo em bg_box; pixels sem essa cor, dentro de obj_box e ligados
    à parte mais sólida do objeto, viram o objeto. Devolve (rgba recortado, caixa x0,y0,x1,y1)."""
    H, W = f.shape[:2]
    R, G, B = f[..., 0], f[..., 1], f[..., 2]
    gr, br = G - R, B - R
    bx0, by0, bx1, by1 = bg_box
    d = np.array([gr[by0:by1, bx0:bx1].mean(), br[by0:by1, bx0:bx1].mean()])
    if np.hypot(*d) < 8:
        raise RuntimeError("o fundo não tem uma cor dominante; o recorte por cor não funciona neste vídeo")
    u = d / np.hypot(*d)
    r = (gr * u[0] + br * u[1]) / (f.max(-1) + 10)    # "quanto da cor do céu": céu alto, objeto neutro baixo
    ox0, oy0, ox1, oy1 = obj_box
    inside = np.zeros((H, W), bool); inside[oy0:oy1, ox0:ox1] = True
    # limite automático (Otsu) entre objeto e céu, medido dentro de obj_box
    v = r[oy0:oy1:2, ox0:ox1:2].ravel()
    hist, edges = np.histogram(v, 256, (np.percentile(v, 0.5), np.percentile(v, 99.5)))
    c = (edges[:-1] + edges[1:]) / 2; w0 = hist.cumsum(); m0 = (hist * c).cumsum()
    w1 = w0[-1] - w0; mu0 = m0 / np.maximum(w0, 1); mu1 = (m0[-1] - m0) / np.maximum(w1, 1)
    i = int(np.argmax(w0 * w1 * (mu0 - mu1) ** 2)); T = c[i]
    half = 0.15 * (mu1[i] - mu0[i])                    # faixa de borda suave
    log(f"[recorte] limite objeto/céu {T:.2f} (objeto ~{mu0[i]:.2f}, céu ~{mu1[i]:.2f})")
    if mu1[i] - mu0[i] < 0.15:
        raise RuntimeError("objeto e fundo têm cores parecidas demais; o recorte por cor não funciona")
    # componente principal, numa versão reduzida (1/4)
    h4, w4 = H // 4, W // 4
    rs = r[:h4 * 4, :w4 * 4].reshape(h4, 4, w4, 4).mean((1, 3))
    ins = inside[:h4 * 4:4, :w4 * 4:4]
    m = ((rs < T) & ins).astype(np.float32)
    m = (_box(m, 2) > 0.5).astype(np.float32)
    if m.sum() == 0:
        raise RuntimeError("nenhum objeto encontrado na região --obj-box")
    seed = np.unravel_index(np.argmax(_box(m, 10) * m), m.shape)
    comp = np.zeros_like(m); comp[seed] = 1
    for _ in range(4000):
        nxt = np.minimum(np.maximum(comp, (_box(comp, 1) > 0).astype(np.float32)), m)
        if (nxt == comp).all(): break
        comp = nxt
    comp = (_box(comp, 3) > 0).astype(np.float32)
    big = np.zeros((H, W), np.float32)
    big[:h4 * 4, :w4 * 4] = np.repeat(np.repeat(comp, 4, 0), 4, 1)
    # alfa fino na resolução original
    a = np.clip((T + half - r) / (2 * half), 0, 1) * big
    # na faixa de dúvida de cor, o brilho decide: parte do objeto que reflete o céu é escura como
    # o objeto; nuvem clara sem cor é bem mais clara que ele -> vira céu
    lum = f.mean(-1)
    sure = (r < T - 2 * half) & (big > 0)
    mo = max(float(np.median(lum[sure])) if sure.any() else 40.0, 10.0)
    unc = np.clip((r - mu0[i]) / (0.25 * (T - mu0[i])), 0, 1)  # 0 = cor típica do objeto, 1 = um pouco mais azulado
    bright = np.clip((lum - 2.4 * mo) / (0.4 * mo), 0, 1)  # bem mais claro que o objeto típico
    a *= 1 - unc * bright
    a = np.maximum(a, (_box(a, 8) > 0.7).astype(np.float32) * big)  # fecha furinhos internos
    a = np.clip(_box(a, 2), 0, 1)
    ys, xs = np.where(a > 0.02)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    log(f"[recorte] objeto em x {x0}-{x1}, y {y0}-{y1} (de {W}x{H})")
    rgba = np.dstack([f[y0:y1, x0:x1], a[y0:y1, x0:x1, None] * 255])
    return np.clip(rgba + .5, 0, 255).astype(np.uint8), (x0, y0, x1, y1)


def telao_plan(src, canvas, center, obj_box, bg_box, obj_h=None, obj_pos=None, t=1.0, log=print):
    """Calcula o recorte do objeto, o corte do fundo e a posição no telão."""
    W, H, rate, fps, N = probe(src)
    CW, CH = canvas
    cl = (CW - center) // 2; cr = cl + center  # telão central: x de cl a cr
    obj_box = obj_box or (0, 0, W, H)
    if not bg_box:
        raise RuntimeError("informe --bg-box: uma região do vídeo só com fundo (sem o objeto)")
    f = grab_frame(src, t, W, H)
    rgba, (x0, y0, x1, y1) = cut_object(f, obj_box, bg_box, log)
    oh = obj_h or CH // 2
    ow = max(2, round((x1 - x0) * oh / (y1 - y0)))
    px, py = obj_pos if obj_pos else (cl, CH - oh)
    if px < cl or px + ow > cr:
        log(f"[aviso] o objeto (x {px}-{px + ow}) passa do telão central (x {cl}-{cr})")
    # fundo: maior retângulo com a proporção do telão dentro de bg_box, centralizado
    bx0, by0, bx1, by1 = bg_box
    bw, bh = bx1 - bx0, by1 - by0
    cw_ = min(bw, bh * CW / CH); ch_ = cw_ * CH / CW
    cw_, ch_ = int(cw_) // 2 * 2, int(ch_) // 2 * 2
    cx = bx0 + (bw - cw_) // 2; cy = by0 + (bh - ch_) // 2
    if cw_ < CW * 0.6:
        log(f"[aviso] o fundo vem de uma região pequena ({cw_}x{ch_}) e será bem ampliado")
    log(f"[telão] {CW}x{CH}, central x {cl}-{cr}; objeto {ow}x{oh} em ({px},{py}); fundo = recorte {cw_}x{ch_} em ({cx},{cy})")
    vf = (f"[0]crop={cw_}:{ch_}:{cx}:{cy},scale={CW}:{CH}:flags=lanczos,setsar=1[bg];"
          f"[1]scale={ow}:{oh}:flags=lanczos[o];[bg][o]overlay={px}:{py}:format=auto")
    return dict(rgba=rgba, filter=vf, guides=(cl, cr), canvas=(CW, CH))


def _write_png(rgba, path):
    h, w = rgba.shape[:2]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}",
                    "-i", "-", path], input=rgba.tobytes(), check=True)


def telao_preview(src, plan, path, t=1.0):
    """PNG de conferência: composição com as bordas do telão central em amarelo e,
    abaixo, o recorte do objeto sobre vermelho."""
    cut = path + ".obj.png"; _write_png(plan["rgba"], cut)
    cl, cr = plan["guides"]; CW, CH = plan["canvas"]
    g = (f"drawbox=x={cl}:y=0:w=3:h={CH}:c=yellow:t=fill,drawbox=x={cr - 3}:y=0:w=3:h={CH}:c=yellow:t=fill,"
         f"drawbox=x=0:y={CH // 2}:w={CW}:h=1:c=yellow@0.5:t=fill")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", src, "-i", cut, "-i", cut,
                        "-filter_complex", plan["filter"] + f",{g}[c];"
                        f"[2]scale=-1:{CH}[o2];color=c=red:s={CW}x{CH}[r];[r][o2]overlay=(W-w)/2:0[m];"
                        f"[c][m]vstack", "-frames:v", "1", path], check=True)
    finally:
        os.remove(cut)


def make_telao(src, out, plan, cap=20.0, crf=16, cube=None, log=print):
    """Compõe o vídeo no telão (intermediário de alta qualidade) e faz o loop dele."""
    outdir = os.path.dirname(os.path.abspath(out)); os.makedirs(outdir, exist_ok=True)
    cut = os.path.join(outdir, "_telao_obj_tmp.png"); comp = os.path.join(outdir, "_telao_tmp.mp4")
    _write_png(plan["rgba"], cut)
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-i", cut, "-filter_complex",
                        plan["filter"] + ",format=yuv420p", "-an", "-c:v", "libx264", "-preset", "slow",
                        "-crf", "10", comp], check=True)
        return make_loop(comp, out, cap, crf, log=log, cube=cube)
    finally:
        for p in (cut, comp):
            if os.path.exists(p): os.remove(p)


def check_seam(path):
    """Compara a virada fim->início com o movimento normal entre quadros do próprio loop."""
    Wt, Ht = 480, 270
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={Wt}:{Ht},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, Ht * Wt).astype(np.float32)
    d = np.abs(np.diff(np.vstack([fr, fr[:1]]), axis=0)).mean(1)
    seam, med, mx = float(d[-1]), float(np.median(d[:-1])), float(d[:-1].max())
    verdict = "ok" if seam <= max(mx, 1.5 * med, 1.0) else "VERIFICAR"
    return seam, med, mx, verdict


def main():
    try: sys.stdout.reconfigure(encoding="utf-8")
    except Exception: pass
    ap =argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", default=["."])
    ap.add_argument("--cap", type=float, default=20.0, help="duração máxima do loop em segundos (padrão 20)")
    ap.add_argument("--jobs", type=int, default=3, help="vídeos em paralelo (4K usa ~1,5 GB RAM cada)")
    ap.add_argument("--crf", type=int, default=16)
    ap.add_argument("--entrada", default="para-processar",
                    help="subpasta com os vídeos a processar (modo pasta; padrão para-processar)")
    ap.add_argument("--out", default="loop", help="subpasta dos loops (modo pasta)")
    ap.add_argument("--originals", default="originals", help="subpasta dos originais (modo pasta)")
    ap.add_argument("--no-move", action="store_true", help="não mover os originais após o sucesso")
    ap.add_argument("--trecho", action="append", default=[], metavar="ARQ=INI-FIM",
                    help="usa só esse trecho do vídeo ARQ, em segundos (ex.: hyperspace-travel.mov=0-7); "
                         "pode repetir para vários vídeos")
    ap.add_argument("--check", action="store_true", help="apenas medir a emenda dos arquivos dados")
    ap.add_argument("--join", action="store_true",
                    help="unir os vídeos em sequência com dissolução (pasta: ordem do nome; arquivos: ordem dada)")
    ap.add_argument("--fade", type=float, default=1.5, help="duração da dissolução no --join, em segundos")
    ap.add_argument("--join-out", default="unidos", help="subpasta do resultado do --join")
    ap.add_argument("--match-color", nargs="?", type=int, const=0, default=None, metavar="N",
                    help="no --join: aplica a paleta de um vídeo aos outros (padrão: o último; N = posição, 1 = primeiro)")
    ap.add_argument("--palette", metavar="ARQ",
                    help="nos loops: aplica a paleta de cores do vídeo ARQ (mesmo método do --match-color)")
    tg = ap.add_argument_group("modo telão (--telao VIDEO)")
    tg.add_argument("--telao", action="store_true", help="recorta o objeto e monta o vídeo no layout do telão, em loop")
    tg.add_argument("--canvas", default="2432x1080", help="tamanho total do telão (padrão 2432x1080)")
    tg.add_argument("--center", type=int, default=1670, help="largura do telão central, centralizado (padrão 1670)")
    tg.add_argument("--obj-box", help="x0,y0,x1,y1 (px do vídeo original): região onde está o objeto")
    tg.add_argument("--bg-box", help="x0,y0,x1,y1 (px do vídeo original): região só com fundo, sem o objeto")
    tg.add_argument("--obj-height", type=int, help="altura do objeto no telão (padrão: metade da altura)")
    tg.add_argument("--obj-pos", help="x,y do canto superior esquerdo do objeto (padrão: borda esquerda do "
                                      "telão central, encostado embaixo)")
    tg.add_argument("--obj-time", type=float, default=1.0, help="segundo do quadro usado para recortar o objeto")
    tg.add_argument("--preview", action="store_true", help="só gera a imagem de conferência, sem o loop")
    a = ap.parse_args()

    def is_video(fp):
        stem, ext = os.path.splitext(os.path.basename(fp))
        return os.path.isfile(fp) and ext.lower() in VIDEO_EXT and not stem.endswith(("-LOOP", "-UNIDO", "-UNIDO-COR"))

    def inbox_of(p, create=True):
        """Pasta do projeto (ou a própria para-processar) -> (pasta de entrada, pasta base de loop/ e originals/).
        Entrada None = o projeto ainda não tem a pasta de entrada (ela é criada vazia)."""
        p = os.path.abspath(p)
        if os.path.basename(p).lower() == a.entrada.lower():
            return p, os.path.dirname(p)
        sub = os.path.join(p, a.entrada)
        if os.path.isdir(sub):
            return sub, p
        if not create:
            return p, p
        os.makedirs(sub, exist_ok=True)
        print(f"Criei a pasta {sub}: coloque nela os vídeos a processar.")
        return None, p

    def base_of(fp):
        """Pasta base para um arquivo avulso: se ele está em para-processar/ (ou numa subpasta de data dela)
        ou em originals/, sobe até a pasta do projeto."""
        d = os.path.dirname(os.path.abspath(fp))
        if os.path.basename(os.path.dirname(d)).lower() == a.entrada.lower():
            d = os.path.dirname(d)                     # para-processar/<data e hora>/
        if os.path.basename(d).lower() in (a.entrada.lower(), a.originals.lower()):
            d = os.path.dirname(d)
        return d

    # Originais processados (modo pasta) vão para para-processar/<data e hora>/, uma pasta por execução.
    stamp = datetime.now().strftime("%Y-%m-%d_%Hh%M")
    done_dir = lambda src_dir: os.path.join(src_dir, stamp)

    trechos = {}
    for t in a.trecho:
        try:
            nome, faixa = t.rsplit("=", 1); ini, fim = faixa.split("-", 1)
            trechos[nome.strip().lower()] = (float(ini or 0), float(fim) if fim.strip() else None)
        except ValueError:
            print(f"--trecho inválido: {t}  (use ARQ=INI-FIM, ex.: video.mov=0-7)"); sys.exit(1)

    if a.check:
        paths = []
        for p in a.paths:
            if os.path.isdir(p):
                src_dir, _ = inbox_of(p, create=False)   # pasta sem para-processar/ (ex.: loop/): mede ela mesma
                if src_dir:
                    paths += [os.path.join(src_dir, f) for f in sorted(os.listdir(src_dir))
                              if is_video(os.path.join(src_dir, f))]
            else:
                paths.append(p)
        for p in paths:
            s, m, x, v = check_seam(p)
            print(f"{v:9s} virada={s:.2f} mediana={m:.2f} max_meio={x:.2f}  {os.path.basename(p)}")
        return

    if a.telao:
        nums = lambda v: tuple(int(x) for x in v.split(",")) if v else None
        if len(a.paths) != 1 or not os.path.isfile(a.paths[0]):
            print("O --telao recebe um único arquivo de vídeo."); sys.exit(1)
        src = a.paths[0]; stem = os.path.splitext(os.path.basename(src))[0]
        base = base_of(src)                            # em para-processar/ ou originals/: resultado vai para a raiz
        outdir = a.out if os.path.isabs(a.out) else os.path.join(base, a.out)
        log = lambda s: print(s, flush=True)
        try:
            cw, ch = (int(x) for x in a.canvas.lower().split("x"))
            plan = telao_plan(src, (cw, ch), a.center, nums(a.obj_box), nums(a.bg_box),
                              a.obj_height, nums(a.obj_pos), a.obj_time, log)
            os.makedirs(outdir, exist_ok=True)
            if a.preview:
                pv = os.path.join(outdir, f"{stem}-TELAO-previa.png")
                telao_preview(src, plan, pv, a.obj_time)
                print(f"[ok] prévia: {pv}"); return
            cube = None
            if a.palette:
                cube = "_paleta_tmp.cube"; log(f"[paleta] usando as cores de {os.path.basename(a.palette)}")
                palette_lut(a.palette, os.path.join(outdir, cube))
            out = os.path.join(outdir, f"{stem}-TELAO-LOOP.mp4")
            try:
                dur = make_telao(src, out, plan, a.cap, a.crf, cube, log)
            finally:
                if cube and os.path.exists(os.path.join(outdir, cube)): os.remove(os.path.join(outdir, cube))
            s_, m_, x_, v_ = check_seam(out)
            print(f"[ok] {out}  {dur:.2f}s  emenda {v_} (virada {s_:.2f} / mediana {m_:.2f} / máx {x_:.2f})")
        except Exception as e:
            print(f"[ERRO] {e}"); sys.exit(1)
        return

    if a.join:
        natural = lambda f: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", f)]
        srcs, folder, base = [], None, None
        if len(a.paths) == 1 and os.path.isdir(a.paths[0]):
            folder, base = inbox_of(a.paths[0])
            if folder is None: return
            srcs = [os.path.join(folder, f) for f in sorted(os.listdir(folder), key=natural)
                    if is_video(os.path.join(folder, f))]
        else:
            for p in a.paths:
                if os.path.isfile(p): srcs.append(p)
                else: print(f"ignorado (não existe ou é pasta): {p}")
        if len(srcs) < 2:
            print("O --join precisa de pelo menos 2 vídeos."); sys.exit(1)
        base = base or base_of(srcs[0])
        ref = None
        if a.match_color is not None:
            ref = len(srcs) - 1 if a.match_color == 0 else a.match_color - 1
            if not 0 <= ref < len(srcs):
                print(f"--match-color fora do intervalo 1..{len(srcs)}"); sys.exit(1)
        name = ("+".join(os.path.splitext(os.path.basename(s))[0] for s in srcs)
                + ("-UNIDO-COR.mp4" if ref is not None else "-UNIDO.mp4"))
        out = os.path.join(base, a.join_out, name)
        print("Ordem: " + "  ->  ".join(os.path.basename(s) for s in srcs), flush=True)
        try:
            dur = join_videos(srcs, out, a.fade, a.crf, log=lambda s: print(s, flush=True), color_ref=ref)
        except Exception as e:
            print(f"[ERRO] {e}"); sys.exit(1)
        print(f"[ok] {os.path.relpath(out, base)}  {dur:.2f}s", flush=True)
        if folder and not a.no_move:
            orig = done_dir(folder); os.makedirs(orig, exist_ok=True)
            for s in srcs:
                dst = os.path.join(orig, os.path.basename(s))
                if os.path.exists(dst): print(f"[aviso] já existe em {orig}, original mantido em {a.entrada}/: {os.path.basename(s)}")
                else: shutil.move(s, dst)
        return

    jobs = []  # (src, out, originals_dir|None)
    for p in a.paths:
        if os.path.isdir(p):
            src_dir, base = inbox_of(p)
            if src_dir is None: continue
            for f in sorted(os.listdir(src_dir)):
                fp = os.path.join(src_dir, f)
                if is_video(fp):
                    stem = os.path.splitext(f)[0]
                    jobs.append((fp, os.path.join(base, a.out, stem + "-LOOP.mp4"),
                                 None if a.no_move else done_dir(src_dir)))
        elif os.path.isfile(p):
            stem = os.path.splitext(os.path.basename(p))[0]
            d = os.path.dirname(os.path.abspath(p))     # arquivo solto em para-processar/: também vai para a pasta de data
            em_entrada = os.path.basename(d).lower() == a.entrada.lower()
            jobs.append((p, os.path.join(base_of(p), a.out, stem + "-LOOP.mp4"),
                         done_dir(d) if em_entrada and not a.no_move else None))
        else:
            print(f"ignorado (não existe): {p}")
    if not jobs:
        print("Nenhum vídeo para processar."); return
    sem_video = set(trechos) - {os.path.basename(j[0]).lower() for j in jobs}
    if sem_video:
        print(f"--trecho: vídeo não encontrado entre os que serão processados: {', '.join(sorted(sem_video))}"); sys.exit(1)

    cubes = {}  # pasta de saída -> nome da LUT da paleta (uma por pasta, criada antes dos jobs)
    if a.palette:
        if not os.path.isfile(a.palette):
            print(f"--palette: arquivo não existe: {a.palette}"); sys.exit(1)
        print(f"[paleta] usando as cores de {os.path.basename(a.palette)}", flush=True)
        for _, out, _ in jobs:
            d = os.path.dirname(os.path.abspath(out))
            if d not in cubes:
                os.makedirs(d, exist_ok=True)
                cubes[d] = "_paleta_tmp.cube"
                palette_lut(a.palette, os.path.join(d, cubes[d]))

    def run(job):
        src, out, orig = job
        try:
            ini, fim = trechos.get(os.path.basename(src).lower(), (0.0, None))
            dur = make_loop(src, out, a.cap, a.crf, log=lambda s: print(s, flush=True),
                            cube=cubes.get(os.path.dirname(os.path.abspath(out))), start=ini, end=fim)
            s, m, x, v = check_seam(out)
            if orig:
                os.makedirs(orig, exist_ok=True)
                dst = os.path.join(orig, os.path.basename(src))
                if os.path.exists(dst):
                    print(f"[aviso] já existe em {orig}, original mantido em {a.entrada}/: {os.path.basename(src)}")
                else:
                    shutil.move(src, dst)
            print(f"[ok] {os.path.basename(out)}  {dur:.2f}s  emenda {v} (virada {s:.2f} / mediana {m:.2f} / máx {x:.2f})", flush=True)
            return (os.path.basename(src), dur, v, None)
        except Exception as e:
            print(f"[ERRO] {os.path.basename(src)}: {e}", flush=True)
            return (os.path.basename(src), None, None, str(e))

    try:
        with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
            results = list(ex.map(run, jobs))
    finally:
        for d, c in cubes.items():
            if os.path.exists(os.path.join(d, c)): os.remove(os.path.join(d, c))

    print("\nResumo:")
    for name, dur, v, err in results:
        print(f"  {'ERRO ' + err if err else f'{dur:6.2f}s  emenda {v}'}  {name}")
    if any(r[3] for r in results): sys.exit(1)


if __name__ == "__main__":
    main()
