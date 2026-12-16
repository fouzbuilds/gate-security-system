Title: Heavy accuracy update: multi-frame voting, plate enhancement, format correction, Ultra tier plan

Assalam-o-Alaikum Ahmar,

Ye update gate par door ki aur halki blurry plates ko behtar parhne ke
liye hai. Settings mein models change karne wala option (Light/Medium/
Heavy, 27 combinations) waisa hi rahega.

Is package mein hai:
1. Multi-frame voting + best-frame selection (code/plate_voting.py)
   — ek blurry frame final plate decide nahi karega.
2. Plate crop enhancement before OCR (code/plate_enhance.py)
   — upscale + contrast + sharpen.
3. Pakistani plate format correction + fuzzy database match
   (code/plate_format.py) — O/0, I/1 jaisi ghaltiyan theek, guard ko
   qareebi registered gaari ka suggestion.
4. Ultra tier ka plan (docs/UPDATE_PLAN.md) — plate YOLO11x 1280px,
   Settings mein 4th option, download sirf select karne par.
5. Low-confidence par guard ko red warning, ghalat number chupke se
   save na ho.

Poora plan aur integration notes docs/UPDATE_PLAN.md mein hain.
Code modules ready hain, bas tracker/OCR pipeline mein jorna hai.

Shukriya!
— Fouz
