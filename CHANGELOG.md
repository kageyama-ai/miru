# Changelog

## 0.2.0

- New, optional: **AI check** panel ("AI の指摘"). The viewer renders the shown version from several angles chosen from the model's size, the server asks Gemini Decision 2 yes/no questions per picture (holes, inside-out faces, z-fighting, spikes, texture stretch/seams, floating parts, black stains, left/right mismatch), and only the suspicious angles are listed with a thumbnail. Clicking one turns the model to that angle.
- Questions, threshold, call limits (per check and per day) and `auto` are set under `"ai"` in the config. Defaults are small (8 per check, 40 per day) and `auto` is off.
- Stops without asking the rest on HTTP 401 / 402 / 403 / 429 and shows one line in the panel.
- Standard library only (`urllib`). Without a `GEMINI_API_KEY` environment variable the panel does not appear and nothing is sent; everything else works as in 0.1.0.
- The tool is now called **miru3D** everywhere (README, window title, startup line), and the repository links in the README point to `kageyama-ai/miru3d`. Environment variable `MIRU_BLENDER` and saved browser settings are unchanged.
- README: the idea behind miru3D ("Human judgment, and a third eye"), how to set the key, and a note that the Gemini API free tier uses submitted content to improve Google's products.

## 0.1.0

- First release.
