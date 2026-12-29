# Start here — Roman Urdu guide (v0.2.0)

Bro, ab DocTestKit sirf CLI library nahi raha. Iske saath proper **local Workbench** bhi hai.

## 1. Windows setup

ZIP extract karo, PowerShell mein project folder open karo:

```powershell
cd D:\doctestkit
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
```

Apna actual extracted folder path use karo. Dependencies ke liye internet chahiye. Environment activate karna zaroori nahi.

## 2. Dashboard launch (recommended)

```powershell
.\.venv\Scripts\python.exe -m doctestkit serve --open
```

Browser mein local Workbench khul jaye ga. Agar browser automatically open na ho, PowerShell mein jo URL aaye usay manually open karna. Workbench pehli baar advanced demo suite generate kare ga.

- Evaluate → baseline → Run evaluation: valid reference results.
- Compare → baseline + demo-bad: intentional failures dekhna.
- Mutation audit → baseline: tool deliberately incorrect values/citations inject karke check kare ga ke testing engine unko catch karta hai.
- Cases & sources → real synthetic PDFs inspect karo.
- History → previous reports reopen/download.
- Regression → do individual runs select karke naye failures check karo.

Local server stop karne ke liye Ctrl+C press karna. History .doctestkit/history mein store hoti hai.

## 3. Scanned PDF support (optional)

Tesseract OCR apne system par install karo aur executable PATH mein add karo. English language data available honi chahiye.

```powershell
.\.venv\Scripts\python.exe -m pip install ".[ocr]"
tesseract --version
.\.venv\Scripts\python.exe -m doctestkit serve --workspace .dtk-ocr --ocr --open
```

Separate workspace use kiya hai taake pehle se generated classic/advanced folder overwrite na ho. OCR image-only PDF ko locally text mein convert kare ga; koi PDF server par upload nahi hoga unless tum khud remote model adapter enable karo.

## 4. CLI example

```powershell
.\.venv\Scripts\python.exe -m doctestkit init demo-suite --profile advanced
.\.venv\Scripts\python.exe -m doctestkit run demo-suite/suite.json --out reports/baseline
.\.venv\Scripts\python.exe -m doctestkit run demo-suite/suite.json --adapter demo-bad --out reports/candidate
.\.venv\Scripts\python.exe -m doctestkit mutate demo-suite/suite.json --out reports/mutation
.\.venv\Scripts\python.exe -m doctestkit regress reports/baseline/report.json reports/candidate/report.json --require-clean
```

Wrong adapter aur regression gate intentionally FAIL hon ge. Yeh expected result hai.

## 5. Apni AI pipeline connect karo

`examples/custom_adapter.py` mein actual callable ka example hai. Apne model/extraction code ko connect karke har field ki value, document ID, page aur quote return karo. Phir Workbench launch karte hue adapter register karo:

```powershell
.\.venv\Scripts\python.exe -m doctestkit serve demo-suite/suite.json --adapter python:examples.custom_adapter:extract --open
```

Client code, API keys, patient files ya proprietary documents GitHub par kabhi public nahi karne.

## 6. Automated tests aur release

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Details dekho TEST_REPORT.md aur docs/release.md mein. GitHub/PyPI public launch se pehle maintainer name, package name aur ownership confirm karni hai. Open-source offer ke liye real adoption aur maintenance matter karti hai; approval guaranteed nahi.
