<div align="center">

# ComplexityLens Studio

**Understand how your Python code scales.**

A local complexity workbench combining CodeBERT, Python syntax analysis, and interactive experiments.

[![Download for Windows](https://img.shields.io/badge/Download-Windows%20v2.0.12-48cce0?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/Pebin-Joseph/ComplexityLens/releases/download/v2.0.12/ComplexityLens-Setup-x64.exe)

[Installation](#run-the-windows-app) · [Features](#features) · [How it works](#how-it-works) · [Model card](#model-card) · [Research and evaluation](EVALUATION.md)

Windows 10 / 11 x64 · Offline analysis · Python 3

</div>

| Graphite | Light |
| --- | --- |
| ![Analyzer in graphite mode](docs/images/analyzer.png) | ![Analyzer in light mode](docs/images/analyzer-light.png) |

## Explore version 2.0

**Analyze code** displays the estimate immediately after inference. Replay the animation to follow a sample of your Python tokens and syntax tree through a schematic neural network to the displayed result. Click the crystalline Core in the header to separate its faces.

| Compare algorithms | Follow the analysis |
| --- | --- |
| ![Rotatable 3D growth curves for four algorithms](docs/images/universe.png) | ![Output and auxiliary space for the pair-sum example](docs/images/space.png) |
| In **Growth explorer**, choose among seven algorithms, drag to rotate and scroll to zoom. Move the input slider from 4 to 128 to compare theoretical counts. Switch to 2D for a flat chart. | Scroll below a full analysis to explore time, space, costly operations and optimization suggestions. Select a source line to inspect it in the editor. |

![Binary search walkthrough with synchronized code and rewind controls](docs/images/binary.png)

Open **Example library → Open binary search walkthrough** to try a different target. In Split view, drag the timeline backward to inspect how each comparison changed the search interval.

![Model Lab in graphite mode showing test metrics and the confusion matrix](docs/images/model-lab.png)

Use the model selector in **Model Lab** to switch the confusion matrix between branches.

| Example Library | Experiment Lab |
| --- | --- |
| ![Example Library with filters and Python examples](docs/images/example-library.png) | ![Experiment Lab with original and variant Python code](docs/images/experiment-lab.png) |

![Project Guide with the demo and result interpretation above the model pipeline](docs/images/project-guide.png)

The sidebar groups pages under **Analyze**, **Learn**, and **Evaluate**. Start with **Analyzer** for the estimate and supporting evidence, or open **Project Guide** for the four-minute demo.

![Function Explorer showing the parsed functions and source preview](docs/images/function-explorer.png)

## Features

**Quick check** shows supported static bounds and source evidence without loading the neural model. **Analyze code** loads CodeBERT on its first use and reuses the model for later runs. Recent identical submissions reuse their full result during the current app session.

Open **Input assumptions** below the editor to add facts about the function's parameters. Enter `text=4` under fixed lengths to analyze a four-character input. Under callback costs, enter `visit=constant` for O(1) work per call, `visit=unknown` to keep the cost as T(visit), or `visit=items` if each call scans the full `items` input. Use commas for multiple entries. Auto labels bounds derived from these facts as conditional and keeps the model's candidate visible. Results assume that callbacks leave collection sizes and loop bounds unchanged.

- **Complexity analyzer** estimates worst-case time complexity with Auto routing and lets you compare the hybrid, CodeBERT and AST-only model scores.
- **Explainable results** show a conditional static upper bound, assumptions, input dimensions and source-linked AST evidence. Expand the explanation to explore agreement or disagreement with the model.
- **Time and space breakdown** links loop work, list growth and sorting to the code. Supported snippets show newly allocated output space and peak auxiliary space separately. For pair collection followed by sorting, the breakdown distinguishes the quadratic pair scan from the O(n² log n) sort and shows the sort workspace.
- **Pair analysis in 3D** appears for the even pair-sum pattern. Edit the sample values and use Play, Pause or Step to watch the result tray fill and then sort. Open Split view to see the source beside the scene. Scrub the timeline in either direction to restore the tray and source highlight for that step.
- **Binary search in 3D** is available from the Example library or command palette. Change the target, then play or scrub through midpoint comparisons and watch the active search interval shrink. Split view highlights the midpoint, range update, or return line for each frame. The walkthrough recognizes the standard inclusive-bound implementation on an ascending sequence.
- **Optimization guidance** identifies recognized costly patterns and explains the conditions and tradeoffs behind suggested changes.
- **Before-and-after comparison** saves an editor baseline and compares code changes, static bounds and model responses in the Experiment Lab.
- **What-if calculator** estimates the work and extra storage involved in replacing repeated list membership checks with a set.
- **Function explorer** opens a Python module, lists its functions and lets you analyze one at a time.
- **Example library and growth explorer** provide worked examples and interactive theoretical growth curves.
- **Model Lab** presents saved evaluation results, confusion matrices and classroom audits.
- **Windows workspace** includes dark and light themes, a collapsible sidebar, drag-and-drop file opening, a command palette, report export and local draft recovery.

## How it works

Python source is encoded by a locally stored CodeBERT model and analyzed as a syntax tree. The workbench combines learned model predictions with structural evidence and presents the assumptions behind any supported static bound. Predictions are educational estimates and should be reviewed against the code and its inputs.

## Run the Windows app

Download [ComplexityLens Studio Setup for Windows x64](https://github.com/Pebin-Joseph/ComplexityLens/releases/download/v2.0.12/ComplexityLens-Setup-x64.exe) and open it on Windows 10 or 11. Setup installs for your account and creates desktop and Start menu shortcuts. From v2.0.10 onward, open Commands and choose **Check for updates**. Starting with v2.0.12, you can watch the download progress. The app verifies the setup, installs the update silently, and restarts with your draft and layout. Earlier versions open the setup wizard for this upgrade. You can also run the newer setup over your existing copy. Your saved draft and layout stay in your user profile. If WebView2 is missing, setup needs internet access to install it. Analysis runs offline. To remove the app, use Windows Settings → Apps. Your editor draft stays under %LOCALAPPDATA%\ComplexityLens.

### Windows performance

Three fresh-profile launches of the installed v2.0.0 setup on one Windows PC gave the following results. Startup runs from process launch to the editor connecting to its local backend. Memory sums private bytes across ComplexityLens and its WebView2 processes, sampled four seconds after each milestone.

| Installed v2.0.0 | Median | Range |
| --- | ---: | ---: |
| Editor ready | 3.42 s | 3.34–3.65 s |
| Idle memory | 275.4 MiB | 275.1–275.5 MiB |
| First full analysis of the default example | 1.68 s | 1.25–1.70 s |
| Memory after analysis | 717.6 MiB | 715.8–717.7 MiB |

With all seven curves selected, a 2.5-second scripted rotation averaged 60 animation callbacks per second in WebView2. The chart recorded zero redraws during a 750 ms idle sample after settling. Frame timing varies with hardware and display refresh rate.

### v2.0.2 encoder maintenance

Three successful fresh-profile launches per installed version on the same Windows PC gave these medians. Both versions analyzed the default example. Memory is total private memory across the app and its WebView2 processes, sampled four seconds after each milestone.

| Measurement | v2.0.1 | v2.0.2 |
| --- | ---: | ---: |
| Editor ready | 3.56 s | 3.66 s |
| Idle memory | 275.4 MiB | 275.2 MiB |
| First full analysis | 1.93 s | 1.81 s |
| Memory after analysis | 715.6 MiB | 715.1 MiB |

The measurements varied across launches, so these samples do not establish a whole-app speedup or memory reduction. The encoder directly removes a temporary float64 array during pooling. With the bundled model, a mixed-length batch of 5 and 282 tokens produced identical pooled embeddings and avoided a 3.3 MiB temporary allocation.

### Encoder memory after longer analyses

The current source disables ONNX Runtime's CPU memory arena and memory pattern cache for the local encoder. On Windows, a four-analysis sequence of 31, 371, 481 and 41 tokens used 730–733 MiB of private memory four seconds later, compared with 791–793 MiB in the same source build with both settings enabled. The installed v2.0.2 release used 799 MiB in one run of that longer workload. These totals include the app and WebView2. The shorter default example in the table above measures a different workload.

The four reports matched the installed v2.0.2 reports exactly after excluding timing. Longer inference calls varied between runs, and the final short call took 42–57 ms with the change versus about 30 ms in the matched baseline. Model weights and the UI remain the same.

The installed v2.0.3 upgrade was also tested against v2.0.2 on the same PC, with two fresh-profile runs per version. After the same four analyses, total private memory fell from 794.9–806.6 MiB to 734.8–739.1 MiB. The app process itself fell from 549.5–552.6 MiB to 489.2–491.8 MiB. Reports matched exactly apart from timing.

### Earlier Windows measurements

These are medians of three alternating launches per release on the same Windows 11 Home x64 PC (build 26300, Intel Core i5-1035G1). Each launch used a fresh app profile. Startup was measured from process launch until the editor connected to the local backend. Memory is private memory summed across the app and its WebView2 child processes.

| Measurement | v1.0.0 | v1.1.0 |
| --- | ---: | ---: |
| Editor ready | 4.96 s | 3.97 s |
| Idle memory, four seconds after editor ready | 716.6 MiB | 287.5 MiB |
| First manual full analysis, once the editor is ready | 78 ms | 1,687 ms |
| Memory after full analysis | 728.4 MiB | 717.6 MiB |

The editor was ready about **20% sooner** and idle memory dropped about **60%**. v1.0.0 preloads CodeBERT and automatically analyzes the sample. v1.1.0 loads CodeBERT on the first full analysis, which moves that cost to the first click. After both versions loaded the model, their memory use was similar. **Quick check** provides a static preview before the model loads.

Both published releases passed installation, local model execution and uninstall on a fresh GitHub-hosted Windows Server 2025 VM. The desktop timing above comes from the Windows 11 PC because the hosted VM did not expose a WebView2 window to the timing harness. [Clean installer check](https://github.com/Pebin-Joseph/ComplexityLens/actions/runs/50961633913)

### Portable build

Extract the Windows x64 archive and open **ComplexityLens.exe** from the extracted folder. Keep the **_internal** folder next to the executable. The portable build includes Python, the analyzer and its model files. It uses the Microsoft Edge WebView2 Runtime already installed on most Windows 10 and 11 computers. If the app reports a missing runtime, install the [Evergreen WebView2 Runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/).

**Ctrl+O** opens a Python file, **Ctrl+S** saves the editor as a Python file, **Ctrl+Enter** analyzes it, and **Ctrl+K** opens the command palette. You can also drop a .py file onto the editor. The desktop app restores the latest editor draft from the current Windows user's local app data. Closing the window also stops its local analysis server.

Build the Windows application using 64-bit Python 3.12, with the model files present in the checkout.

    python -m pip install -r requirements-desktop.txt
    powershell -NoProfile -ExecutionPolicy Bypass -File build-windows.ps1

The portable folder is generated at **dist/ComplexityLens**.

To compile the setup executable, install NSIS 3 and run **build-setup.ps1** after the desktop build. Pass **-Compiler** with the full path to makensis.exe if needed. The script downloads and verifies Microsoft's WebView2 bootstrapper and writes **dist/ComplexityLens-Setup-x64.exe**.

## Run in a browser

1. Extract the entire project archive to a folder you can write to.
2. On Windows, open **Start ComplexityLens.cmd**. The launcher looks for 64-bit Python 3.12, including the Python runtime bundled with Codex. If neither is available, install [Python 3.12](https://www.python.org/downloads/release/python-31210/) and open the launcher again.
3. The first launch installs the included Windows wheels into the project’s .runtime folder. The browser opens when the server is ready. Keep the terminal open while you use the app, and press **Ctrl+C** there to stop it.

The encoder, tokenizer and trained classifier weights ship with the project. The Windows launch uses no external API or network download. The local address is normally **http://127.0.0.1:8765/**. The terminal prints the actual address if the default port is occupied.

For a manual launch with an existing Python 3.12 environment:

    python -m pip install -r requirements.txt
    python app.py --open

For a Windows manual installation from the supplied wheels, add --no-index --find-links wheels to the pip install command. Other platforms use the normal package index and the same model files.

## Demo flow

For a file with several functions, open **Function explorer** and paste or upload up to 32 KiB of Python. Filter by qualified name, preview the original line range, and analyze a selected function. The explorer retains the full module in the current tab. Predictions cover the extracted function in isolation, so costs of external helpers require separate reasoning. Individual functions still have the 512-token model limit.

The analyzer and Experiment Lab also show a token + AST classification. To reproduce the experiment after the core training and reliability steps, run **python train_tokens.py codecomplex-python.jsonl**. It uses the saved split manifest, learns a vocabulary on training rows, and bundles its own small offline checkpoint.

- Analyze **Repeated membership** and use **Why the estimates differ** to jump from a bound to the lines that support it. The panel shows input sizes and the static assumptions.
- Choose **Save baseline** in the editor, edit the program, and choose **Compare with editor**. Run the comparison to see added and removed lines, both static bounds, and how each model responded. The baseline lasts for the current page session.
- Open **Optimizations** and expand **What if I build a set?** under **Index repeated membership lookups**. Try 1,000 list entries with one query and then 100 queries. The calculator shows estimated operations and extra storage under the stated assumptions.

The [reliability study](RESEARCH.md) documents the ensemble, validation-derived review cutoff and per-class coverage. After retraining the three heads, run the reliability experiment to regenerate those results.

Open **Experiment lab** for an audience prediction exercise. Select **Change one loop bound**, ask the audience to predict how the variant scales, then compare both versions. The results show conditional static bounds, changes to AST features and the total variation distance between each model’s class scores. Repeat with **Rename a variable** to test sensitivity to naming. You can edit either function to design a custom experiment. Downloading an experiment JSON includes both source snippets and their results.

| Show | Explain |
| --- | --- |
| **Analyzer → Repeated membership → AST evidence** | Click the membership evidence to highlight the exact source line. Explain the two input sizes, q queries and m allowed entries. |
| **Optimizations** | A stable list can support faster average membership lookups using a set if both stored values and queries are hashable. Discuss memory, aliasing and equality assumptions. |
| **Fixed inner bound → Nested pair search** | An inner range(8) contributes constant work per outer iteration. Two loops over the input can produce quadratic work. Compare the example’s worked argument with each model’s prediction. |
| **Growth explorer** | Compare theoretical operation counts at different input sizes. The plot uses a logarithmic vertical axis and unit coefficients. |
| **Model lab** | Start with held-out macro-F1. Change the confusion matrix to AST only or CodeBERT and discuss where each model makes mistakes. |
| **Download report** | Export the current class scores, evidence and rule conditions as Markdown or JSON. Exports omit the user’s original code. |

Other examples cover halving, sorting, recursion, repeated slice sums and list-based queues. For simple functions, the analyzer also shows a conditional static upper bound and the source lines used to derive it. The workbench accepts pasted code and UTF-8 .py files. Ctrl+Enter runs inference. Recent runs are available in the open tab for comparison and restoration.

When a problem guarantees an exact length, include it in the function so Auto can explain the bound. For example, the two scans below take constant time on four-character inputs. Remove the assertion to analyze arbitrary-length strings, where the scans take O(n).

```python
def score(text):
    assert len(text) == 4
    return text.count('+') - text.count('-')
```

## Model card

The analyzer opens in **Auto**. For a familiar short single function it uses a supervised nearest-neighbor classifier that combines structural features with the original hybrid's seven class scores. The classroom labels include exponential growth and a two-input product. The UI reports a neighbor vote share, which measures agreement among nearby training templates. Other snippets use the contest classifier, a blend of a ridge model and the three-head ensemble. Use the Hybrid button to inspect the original response.

Open **Model lab → Classroom error audit** for the per-snippet before-and-after predictions, including misses. The classroom training bank contains 92 labeled functions generated from 46 named templates, including identifier variants. Rebuild and audit it after training the original heads:

    python train_classroom.py
    python train_contest.py codecomplex-python.jsonl embeddings.npz
    python train_linearithmic.py codecomplex-python.jsonl embeddings.npz
    python audit_unseen_contests.py
    python audit_classroom.py codecomplex-python.jsonl embeddings.npz

| Component | Implementation |
| --- | --- |
| Neural branch | Microsoft CodeBERT base, frozen. The bundled ONNX Community export uses int8 weights. Mean pooling over non-padding positions yields a 768-dimensional vector. |
| Symbolic branch | 45 features under schema ast-v1, including loop bounds and depth, recursion, sorting, membership and collections. Counts are transformed with log(1 + count). |
| Fusion and baselines | Concatenation yields 813 inputs for the hybrid. Each branch trains its own 96 → 48 → 7 multilayer classifier with ReLU, dropout, Adam, and L2 regularization. |
| Model selection | Train with seed 733. Fit input scaling on the training data only. Select each head by validation macro-F1 and fit its temperature on validation cross-entropy. |
| Inference | Python source only, 32 KiB and at most 512 CodeBERT tokens including special tokens. Oversize requests return a clear error. The app binds to loopback, uses the source as data for parsing and encoding, and keeps submission history in the open browser tab. |
| Explanation | AST structure and optimization rules are displayed independently of the neural scores. Recommendations are conditional and do not edit the source. |

The application is an educational estimate of a benchmark category. Model disagreement and short out-of-distribution snippets are useful discussion cases. The AST cannot generally determine runtime values, imported library costs, custom operator semantics, exact bounds or aliasing. Separate input dimensions such as q and m may fall outside the single-label taxonomy. Scores are temperature scaled on the validation split. A probability can still be misleading for a new kind of input.

The optional static bound supports a restricted single-function subset with built-in sequences and unit-cost scalar operations. It adds branches and sequential regions asymptotically, multiplies nested loop work, and recognizes fixed ranges, simple halving, annotated sequence membership and sorting. Unsupported constructs yield no static bound. The held-out classification metrics apply to the three learned heads.

The [evaluation summary](EVALUATION.md) records the measured comparison and common errors. The complete metrics are also available in the app’s Model Lab.

## Dataset card

- **Source.** CodeComplex Python, released by Baik et al. at Findings of EMNLP 2025. The downloaded file had 4,900 Python rows and 277 problem IDs. The project uses only source text, complexity label and problem ID. [Paper](https://aclanthology.org/2025.findings-emnlp.1069/) · [Dataset repository](https://github.com/sybaik1/CodeComplex/tree/main/data)
- **Label mapping.** constant, logn, linear, nlogn, quadratic, and cubic map to O(1), O(log n), O(n), O(n log n), O(n²), and O(n³). The raw seventh label is np, called NP-hard by the paper and displayed as **NP-hard***. The dataset class is separate from a formally proven NP-hardness result or a specific exponential function.
- **Preprocessing.** Reject samples beyond 512 CodeBERT tokens and samples the local Python parser cannot handle. Collapse exact Python AST duplicates, which removes position and comment differences. Drop conflicting labels within a duplicate group. Link problem groups that share an exact AST before splitting. Broader semantic and near-duplicate detection are outside the duplicate check.
- **Partitioning.** Use a deterministic group assignment with target ratios 70/15/15 and balance class counts where groups allow. Training, validation and test do not share exact AST signatures or problem groups. This is a custom held-out split, so scores should be compared within this experiment.
- **Data access.** The archive carries trained heads, derived evaluation, row IDs and AST hashes. Original Codeforces source rows are fetched separately from the paper’s public repository. The CodeComplex repository does not show a dataset-specific license in its visible file tree. Consult upstream terms before redistributing raw source rows.

## Reproduce the experiment

From the project folder with its Python dependencies installed:

    curl -L https://raw.githubusercontent.com/sybaik1/CodeComplex/main/data/python_data.jsonl -o codecomplex-python.jsonl
    python embed_dataset.py codecomplex-python.jsonl embeddings.npz
    python train.py codecomplex-python.jsonl embeddings.npz
    python -m unittest -v test_workbench.py

The benchmark snapshot used for the delivered experiment has SHA-256 **0cf4923ad68e57a42392b4f4787476fed9392d182c886f4aec73cd70175e1c3b**. If upstream changes, the downloaded file will produce a different experiment. Encoding all eligible samples on CPU can take several minutes. The embedding cache is tied to the input file digest and the encoder revision.

- **Encoder revision.** onnx-community/codebert-base-ONNX at a3bd68431310dbfdcf5dd0bae883cc6983415d81, onnx/model_int8.onnx. [Pinned ONNX export](https://huggingface.co/onnx-community/codebert-base-ONNX/tree/a3bd68431310dbfdcf5dd0bae883cc6983415d81)
- **Model artifacts.** models/heads.npz holds the trained weights, scaling and temperatures. models/evaluation.json records each branch’s held-out metrics, per-class metrics, validation trace, split counts, confusion matrix and calibration bins. models/split_manifest.json records membership in each split.
- **Sources.** Feng et al., *CodeBERT: A Pre-Trained Model for Programming and Natural Languages* and the corresponding Microsoft repository. The upstream CodeBERT license is included alongside the model assets. Third-party library license texts remain in their respective wheels. [CodeBERT paper](https://aclanthology.org/2020.findings-emnlp.139/) · [Microsoft CodeBERT](https://github.com/microsoft/CodeBERT)
