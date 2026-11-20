# Generated dashboard icon review

This resemblance-based review is superseded by [the action-based review](icon-review-actions.md).
The user's real phone screenshot exposed weaknesses in semantic accuracy,
background contrast, and grouping that the original synthetic review missed.

Reviewed 2026-11-20 by a separate AI reviewer who did not implement the icons.
The review compared original and replacement controls in actual-size Chromium
and WebKit screenshots at 1024 × 768, 1024 × 694, 390 × 844, and 320 × 568.
Screens used synthetic state without media metadata or artwork.

The first review held deployment for calendar and volume-control haze, a dim-bulb
blemish, patio and office artifacts, and a speaker cabinet that became ambiguous
at the smallest size. Revised artwork removed the distracting artifacts, used
the established briefcase mnemonic for Office, and used the conventional
side-on speaker silhouette. The reviewer inspected the revised screenshots and
approved deployment: all 15 replacements were equally clear or clearer.

| Replacement | Compared with original emoji |
| --- | --- |
| Bathroom bathtub | Equally clear |
| Closet hanger | Clearer |
| Bedroom bed | Equally clear |
| Patio umbrella | Clearer |
| Kitchen saucepan | Clearer |
| Living Room sofa | Equally clear |
| Guest Bathroom toilet | Clearer |
| Office briefcase | Equally clear |
| Speaker | Equally clear |
| Bright bulb | Clearer |
| Half-filled dim bulb | Equally clear |
| Slashed off bulb | Clearer |
| Aligned volume sliders | Clearer |
| Falling blocks | Clearer |
| Planner calendar | Equally clear |

The final set uses consistent ivory/teal colors and rounded silhouettes, without
words or added visual density. Retained favorite, arrow, transport, animation,
and status emoji remain understandable. Minor alpha speckles visible only in
source-resolution inspection do not interfere at display size.

Automated browser checks passed in Chromium and WebKit for both tablet and both
phone viewports: no broken PNGs, icon clipping, page overflow, or JavaScript
errors. Sixteen room changes retained the expected icons; unknown speaker
membership recovered correctly; simulated PNG failures restored the original
emoji in both engines. Preview checks forwarded no device actions.

This is independent AI visual review of synthetic screenshots, not human
usability testing or a physical iOS 12 device check. The final generation and
refinement prompts are in [icon-artwork.json](icon-artwork.json); deployed
artwork lives in `../ExpressServer/src/public/img/icons/v1/`.
