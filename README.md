<p align="center">
  <img src="web/assets/wxcrop_logo_wordmark.png" width="440" alt="WxCrop" />
</p>

<p align="center"><b>Weather × crop: county-level hazard signals, the agricultural evidence behind them, and calibrated crop-loss estimates for any past or forecast date.</b></p>

<p align="center">
  <img src="docs/screenshots/web_ui_2026-11-16.png" width="900" alt="WxCrop: chat panel, hazard layers and the parcel map" />
</p>

WxCrop is an interactive assistant that connects county-level weather hazard signals with the agricultural evidence behind them, and estimates the share of crop value likely to be lost on any past or forecast date. The map shows dated agricultural parcels with their crop, growth stage and vulnerability, the weather inputs of a chosen hazard (hurricane, freeze, drought and heat) and a weather-only hazard index for the day. The chat answers questions about crops, weather and loss with numbers computed by the same code that draws the map.

This repository holds the application, the data it reads, and the record of every analysis behind it (the pre-registered rules, the scripts and the result files). The Florida data and analyses are the demonstration. The method applies to any region with parcel-level crop data and daily weather.

## Quick start

WxCrop runs entirely on your computer and opens in your browser. Nothing you do is sent to anyone else.

1. On the GitHub page of this repository press **Code**, then **Download ZIP** (about 600 MB), and unzip it. With Git you can run `git clone https://github.com/HamiltonMYu/WxCrop.git` instead.
2. Open the unzipped folder and start WxCrop:

   | System | Do this |
   |---|---|
   | Windows | double-click **`start-wxcrop.bat`** |
   | macOS | double-click **`start-wxcrop.command`** |
   | Linux | run **`./start-wxcrop.sh`** |

3. Say yes when the window offers to install the chat tool, and sign in with your ChatGPT account in the browser tab that opens.
4. If the page does not open or the chat stays off after the sign-in, close the window and start WxCrop again.

The first start sets everything up by itself and takes several minutes: a private copy of Python if your computer has none, the Python packages, and on request the Codex CLI that answers the chat with your own ChatGPT subscription. Later starts take seconds. The page opens at `http://127.0.0.1:8200`. Keep the window open while you use WxCrop and close it to stop. The **Connections** button on the page shows what is connected. No data key is needed, every weather source is public. Without the chat tool the maps and loss estimates work and only the chat is off.

If the Codex CLI is not installed, the start script installs it for your user account. It does not go into the WxCrop folder, so deleting the folder removes WxCrop and its private Python and leaves Codex in place. To remove Codex as well, uninstall it yourself. Its program files are in `%LOCALAPPDATA%\Programs\OpenAI\Codex` and `%USERPROFILE%\.codex\packages` on Windows, and in `~/.local/bin` and `~/.codex/packages` on macOS and Linux.

The packages that the first start downloads are cached by pip, and by uv when a private Python was set up, in their cache folders under your user directory. Deleting the WxCrop folder leaves those caches in place. `pip cache purge` and `uv cache clean` clear them.

If macOS refuses to open the `.command` file because it came from the internet, right-click it, choose **Open**, then **Open** again. If Windows shows a blue SmartScreen box, press **More info**, then **Run anyway**.

## What is in the repository

| Path | Content |
|---|---|
| `local_app.py`, `api.py` | The local server and the FastAPI backend: weather layers, parcels and calendars, hazard indices, loss assessment, chat |
| `Agents/` | Weather readers (ERA5, HRRR, AORC, PRISM, gridMET, NBM, NHC), hazard layers, crop phenology, loss models, chat tools |
| `web/` | The single-page front end (Leaflet) |
| `Florida_Agriculture/` | Crop calendars, crop value tables, FSAID parcel files, their sources and build scripts |
| `Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/` | The analysis record: one folder per analysis, listed in [`docs/ANALYSES.md`](docs/ANALYSES.md) |
| `Florida_Agriculture/Test_Questions/farm_rb/review_archive/` | The specialist review of the assistant's answers |
| `docs/` | Data sources and processing, parcel vulnerability rules, causal design, dollar outputs |
| `test_cases/` | Unit tests: `python -m unittest discover -s test_cases` |

Two caches are created while the app runs and are not part of the repository: PRISM daily minimum temperature and gridMET yearly files.

## Paper

The method and its tests are described in the manuscript (arXiv:2610.40641). Every number in the paper traces to a result file in this repository.

## License

MIT, see [`LICENSE`](LICENSE).
