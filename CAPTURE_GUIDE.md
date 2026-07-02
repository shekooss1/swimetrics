# Filming one clip SWIM AI can actually analyze

Goal: a single clean **side-on underwater pass** where the swimmer is **big** and
nothing is overlaid. Get this right and we find out, today, how much works.

## Must-haves (in order of impact)

1. **Hold the camera still.** Tripod, a pole braced on the wall, or wedged in the
   gutter. The moving/panning camera is the #1 reason analysis fails. If you
   *must* move, pan slow and smooth — no jerks.
2. **Side-on.** Camera perpendicular to the lane, looking *across* at the swimmer
   from the side. An underwater viewing window is perfect; otherwise a phone or
   GoPro in a waterproof case on a pole, held just under the surface.
3. **Swimmer fills the frame.** Frame roughly a 5–8 m zone so the swimmer is at
   least **half the frame width** as they pass — not the whole pool with a tiny
   figure. Big swimmer beats long clip.
4. **Landscape + RAW.** Film horizontal. Send the *original* file — no crop to
   vertical, no black bars, no title/logo, no filters. (The NKS reels can't be
   measured because the overlay covers the image.)
5. **Keep the surface in shot.** The top water line must be visible so we can
   measure depth below the surface.

## For real distances (scale + depth)

- Put something of **known size** in the shot: the lane rope (lanes are 2.5 m
  apart) or the backstroke flags. Or tape two marks exactly 1 m apart on a pole
  and let it sit visible in the frame at the start.
- Bonus: a 2-second pan across a pool depth marking.

## Settings

- 1080p or higher; **60 fps** if your phone offers it (much better for kick rate).
- One swimmer, contrasting cap/suit, clear water, don't shoot straight into glare.

## Then send it

Drop the file in `C:\Swimming-analysis\ai\videos` and tell me:
- the **filename**,
- **fin type** (monofin / bi-fins),
- roughly **how many metres** are in view.

I'll run detection + body-angle + kick-count + depth on it and show you, frame by
frame, exactly what we can and can't measure from good footage.
