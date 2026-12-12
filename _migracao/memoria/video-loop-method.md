---
name: video-loop-method
description: Preferred method for turning motion-background videos into seamless loops (full-length contrast-preserving crossfade)
metadata:
  type: feedback
---

For seamless loops of abstract motion-background videos, the user chose the "full crossfade" version: loop length L = half of the clip, and the blend covers the whole loop (out(t) = blend(src(L+t) -> src(t)), weight going 0->1 over the entire loop with a smoothstep curve). The blend preserves contrast: low frequencies are mixed linearly, high frequencies with cos/sin weights. Encode with H.264 CRF 16, preset slow, at the source fps.

**Why:** a short linear crossfade (1.5 s) had no measurable jump at the seam, but the user still saw the moment of change, because the pattern visibly "dissolves". Spreading the blend over the whole loop removes that moment. Searching for similar cut points did not help: in these clips the fluid never comes back to a pattern like its start.

This method is packaged as the personal skill `loop-video` (~/.claude/skills/loop-video). Use that skill for loop requests. Folder layout: root = to process, loop/ = results, originals/ = originals. Max loop length: 20 s.

**How to apply:** use this method by default for loop requests in the project folder (the one holding `_migracao`). Mention that source clips under 10 s give short loops, where the repetition itself shows.
