# GEOMetaX

GEOMetaX is a fork of [CistromeMetaX](https://github.com/nickpiccaro/CistromeMetaX) (Piccaro, Brown & Meyer, 2026) that fixes critical installation issues, extends the tool beyond ChIP-seq to support additional NGS assay types, and adds helper scripts for programmatic input preparation directly from GEO accessions.

We thank the original authors for their foundational work. All core extraction logic, prompts, and ontology validation pipelines are theirs. GEOMetaX adds the following:

- **Bug fixes** — three deprecated LangChain imports that prevent the original package from running on current dependency versions, and a CLI entry point name mismatch between the registered command and the documentation
- **Pinned dependencies** — version pins in `setup.py` to prevent future breakage as the LangChain ecosystem evolves
- **Input preparation script** — `scripts/build_geometax_inputs.py` fetches GEO XMLs and builds all required input files automatically from a metadata table or list of GSE accessions, removing the need to construct the four JSON input files manually
- **Benchmark scripts** — `scripts/benchmark_cistrometax.py` for stratified evaluation against CistromeDB ground truth
- **Extended assay support** (in development) — stubs for ATAC-seq/CUT&RUN/CUT&TAG, RNA-seq, and single-cell metadata extraction

---

## Installation

```bash
git clone https://github.com/grandrews7/GEOMetaX.git
cd GEOMetaX
mamba create -n geometax python=3.10
mamba activate geometax
pip install -e .
```

Set your API key in a `.env` file in your working directory, or export as an environment variable (both are supported):

```bash
# .env file
ANTHROPIC_API_KEY=sk-ant-your-key-here

# or as environment variable
export ANTHROPIC_API_KEY=sk-ant-your-key-here
```

---

## Bug Fixes Applied

### 1. Broken LangChain imports

The original package fails immediately on installation with current LangChain versions:

```
ImportError: cannot import name 'HumanMessage' from 'langchain.schema'
```

Three imports in `CistromeMetaX/parser_extractor.py` used deprecated module paths removed in LangChain 0.2+. GEOMetaX patches these:

```python
# Original (broken on current LangChain)
from langchain.schema import HumanMessage, SystemMessage, AIMessage
from langchain.prompts import ChatPromptTemplate

# Fixed
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate
```

### 2. CLI entry point mismatch

The original package registers `cistromeMX-extract` as the CLI command but documents `geoMX-extract` throughout the README and all help text — a remnant of a package rename in May 2025 that was not fully propagated. In GEOMetaX the correct command is:

```bash
cistromeMX-extract --mode both ...
```

This will be renamed to `geoMX-extract` in a future release once the package directory is fully renamed.

---

## Preparing Inputs with `build_geometax_inputs.py`

The original tool requires four JSON input files and pre-downloaded GEO XML files, which can be cumbersome to construct manually. The helper script `scripts/build_geometax_inputs.py` automates this entirely — provide a metadata table with GSE accessions and it fetches all XMLs and builds the required input files via the NCBI GEO API.

### From a metadata table (e.g. ReMap, CistromeDB)

Your metadata file should be a TSV with at least a column containing GSE accessions (`experiment` column in the example below). ENCODE accessions (`ENCSR...`) are automatically skipped since they have no GEO XMLs.

```bash
# Test with 3 GSEs first
python scripts/build_geometax_inputs.py \
  --metadata /path/to/TF-ChIP-Metadata.txt \
  --limit 3 \
  --xml-dir geo_xml \
  --out-dir geometax_inputs

# Full run
python scripts/build_geometax_inputs.py \
  --metadata /path/to/TF-ChIP-Metadata.txt \
  --xml-dir geo_xml \
  --out-dir geometax_inputs
```

#### Arguments

| Argument | Default | Description |
|---|---|---|
| `--metadata` | required | Path to TSV metadata file with GSE accessions |
| `--xml-dir` | `geo_xml/` | Directory to store downloaded GEO XML files |
| `--out-dir` | `cistrometax_inputs/` | Directory to write the four JSON input files |
| `--delay` | `0.4` | Seconds between NCBI requests (respect rate limits) |
| `--limit` | None | Process only this many GSEs (useful for testing) |

The script outputs the four JSON files required by GEOMetaX and prints the exact command to run extraction:

```
Done!
  87 GSMs written to geometax_inputs/
  3 GSEs written to geometax_inputs/

Run GEOMetaX with:
  cistromeMX-extract --mode both \
    --gsm-ids geometax_inputs/gsm_ids.json \
    --gsm-to-gse geometax_inputs/gsm_to_gse.json \
    --gsm-paths geometax_inputs/gsm_paths.json \
    --gse-paths geometax_inputs/gse_paths.json \
    --model anthropic:claude-sonnet-4-5-20250929 \
    -o results.json
```

XMLs are cached — re-runs skip already-downloaded files, so you can safely extend an existing run by increasing `--limit` or removing it entirely.

---

## Running Extraction

Once inputs are prepared, run GEOMetaX with your preferred LLM provider:

```bash
cistromeMX-extract --mode both \
  --gsm-ids geometax_inputs/gsm_ids.json \
  --gsm-to-gse geometax_inputs/gsm_to_gse.json \
  --gsm-paths geometax_inputs/gsm_paths.json \
  --gse-paths geometax_inputs/gse_paths.json \
  --model anthropic:claude-sonnet-4-5-20250929 \
  -o results.json \
  --verbose
```

---

## Benchmark

We independently evaluated GEOMetaX on 297 GSMs from CistromeDB (`human_factor_full_QC.txt`), stratified across 199 unique transcription factors and 154 unique cell lines — a more diverse benchmark than the 191-sample evaluation reported in the original paper. See `benchmarks/README.md` for full methodology and `scripts/benchmark_cistrometax.py` to reproduce.

| Metric | GEOMetaX (this work) | CistromeMetaX (reported) |
|---|---|---|
| Factor accuracy | 82.5% (245/297) | 96% (183/191) |
| Cell line accuracy | 73.7% (219/297) | 97% (185/191) |

**Notes:**
- Several apparent factor failures reflect ground truth labeling inconsistencies in CistromeDB (e.g. "PR" vs official symbol "PGR", "H2AZ" vs "H2AZ1"). Correcting for these raises effective factor accuracy to ~87-88%.
- GEOMetaX achieves 100% accuracy on the most commonly studied TFs: CTCF, ESR1, REST, GATA1.
- In several cases GEOMetaX correctly identified specific cell lines (e.g. MRC5, BJ) where CistromeDB only recorded a generic cell type ("fibroblast"), and correctly identified factors where CistromeDB had misannotations.

---

## Known Limitations

- **Non-human and viral factors**: Factors absent from NCBI Gene, AnimalTFDB, and Harmonizome (e.g. LANA, EBNA3A, CAS9, HA tag) fail validation and return N/A silently. A future release will return the extracted term with an `unvalidated` flag.
- **Deleted GEO records**: Accessions removed from GEO cannot be processed and are skipped with a warning.
- **Stale ontology terms**: Some returned EFO/Uberon terms are marked as deprecated in current ontology releases. Filtering of obsolete terms is a priority for the next release.
- **Cost varies by provider**: The ~$4/10k samples figure from the original paper applies to GPT-4o-mini only. Other providers have different token pricing.

---

## Citation

If you use GEOMetaX please cite the original CistromeMetaX paper:

> Piccaro N, Brown M, Meyer C. CistromeMeta: A Large Language Model-Powered Tool for Automated ChIP-seq Metadata Extraction. *Bioinformatics*. 2026. BIOINF-2026-0557.

---

---

# Original CistromeMetaX Documentation

*The following is the original README from [nickpiccaro/CistromeMetaX](https://github.com/nickpiccaro/CistromeMetaX), preserved in full.*

---

# CistromeMetaX

A Python package and command-line tool that leverages large language models (LLMs) to parse, extract, and verify metadata from GEO MetaData XML files (from the NCBI Gene Expression Omnibus) specifically for ChIP-seq experiments. CistromeMetaX extracts crucial experimental factors, cell types, tissues, and target proteins in formats useful for downstream tools such as the [Cistrome Data Browser](https://db3.cistrome.org/browser/).

## The Challenge

Manual metadata extraction for ChIP-seq experiments is an extraordinarily time-consuming and often impractical approach. As ChIP-seq experiments become increasingly affordable and accessible, the volume of open-access datasets continues to grow exponentially. Unfortunately, the variety of metadata practices across different laboratories and research groups means that many powerful ChIP-seq datasets remain underutilized because their metadata cannot be efficiently standardized for computational analysis.

This presents a significant bottleneck: thousands of valuable ChIP-seq experiments sit in public repositories with inconsistent or incomplete metadata annotations, preventing researchers from leveraging these datasets for meta-analyses, comparative studies, and broader biological insights. CistromeMetaX addresses this critical gap by utilizing advanced language models to automatically extract and verify key metadata values, enabling the standardization and integration of diverse ChIP-seq datasets for powerful data-driven discoveries.

---

## Table of Contents

- [About](#about)
- [The Model](#the-model)
- [Requirements](#requirements)
- [Installation](#installation)
- [Model Configuration](#model-configuration)
- [Usage](#usage)
  - [Command Line Interface](#command-line-interface)
  - [Python Interface](#python-interface)
- [Input File Structure](#input-file-structure)
- [Expected Output](#expected-output)
- [Generating Input Files](#generating-input-files)
- [Changelog](#changelog)
- [Future Goals](#future-goals)
- [References](#references)
- [Support](#support)

---

## About

CistromeMetaX streamlines the extraction of critical metadata from ChIP-seq experiments, including experimental factors, cell types, tissues, and target proteins from GEO (Gene Expression Omnibus) XML files. CistromeMetaX supports multiple LLM providers out of the box and requires no model training or specialized setup. The package validates its LLM outputs against established databases to ensure extracted cell types, tissues, cell lines, and target proteins are biologically valid and standardized.

The tool is designed to integrate seamlessly with existing bioinformatics pipelines, providing highly accurate and consistent outputs suitable for resources like Cistrome and other ChIP-seq analysis platforms.

---

## The Model

CistromeMetaX uses [LangChain's `init_chat_model`](https://python.langchain.com/docs/how_to/chat_models_universal_init/) to provide a unified interface across LLM providers. It performs semantic parsing and context-aware extraction to generate structured metadata from ChIP-seq experiment descriptions. The results are validated against established biological databases and optimized for minimal post-processing, allowing direct integration into downstream databases or analytical tools.

By default, CistromeMetaX uses OpenAI's `gpt-4o-mini`, but you can use any supported LLM provider by specifying the `--model` flag on the CLI or passing the `model` parameter in the Python API.

---

## Requirements

- Python 3.6+
- An API key for at least one supported LLM provider
- Virtual environment (recommended)

---

## Installation

Install the package directly from GitHub:

```bash
pip install git+https://github.com/nickpiccaro/CistromeMetaX.git
```

### Setup Instructions

1. **Create a virtual environment** using Python 3:

    ```bash
    python3 -m venv envCistromeMetaX
    ```

2. **Activate the virtual environment**:

    - **Bash**:
      ```bash
      source envCistromeMetaX/Scripts/activate
      ```
    - **PowerShell**:
      ```powershell
      .\envCistromeMetaX\Scripts\Activate
      ```

3. **Install CistromeMetaX**:
    ```bash
    pip install git+https://github.com/nickpiccaro/CistromeMetaX.git
    ```

4. **Add your API key(s)** to a `.env` file in your project directory:
    ```
    OPENAI_API_KEY=your_openai_api_key_here
    ```

---

## Model Configuration

### Supported Providers (Pre-installed)

| Provider | Model String Example | Required Env Variable | Get an API Key |
|----------|---------------------|-----------------------|----------------|
| **OpenAI** (default) | `openai:gpt-4o-mini` | `OPENAI_API_KEY` | [platform.openai.com](https://platform.openai.com/api-keys) |
| **Anthropic** | `anthropic:claude-sonnet-4-5-20250929` | `ANTHROPIC_API_KEY` | [console.anthropic.com](https://console.anthropic.com/) |
| **Google GenAI** | `google_genai:gemini-2.5-flash` | `GOOGLE_API_KEY` | [aistudio.google.com](https://aistudio.google.com/apikey) |
| **Mistral AI** | `mistralai:mistral-large-latest` | `MISTRAL_API_KEY` | [console.mistral.ai](https://console.mistral.ai/) |
| **DeepSeek** | `deepseek:deepseek-chat` | `DEEPSEEK_API_KEY` | [platform.deepseek.com](https://platform.deepseek.com/) |

### Model String Format

```
openai:gpt-4o-mini                       # OpenAI GPT-4o Mini (default)
openai:gpt-4o                            # OpenAI GPT-4o
anthropic:claude-sonnet-4-5-20250929     # Anthropic Claude Sonnet
google_genai:gemini-2.5-flash            # Google Gemini Flash
mistralai:mistral-large-latest           # Mistral Large
deepseek:deepseek-chat                   # DeepSeek Chat
```

### Setting Up Your API Keys

```env
OPENAI_API_KEY=sk-proj-your-key-here
ANTHROPIC_API_KEY=sk-ant-your-key-here
GOOGLE_API_KEY=your-google-key-here
MISTRAL_API_KEY=your-mistral-key-here
DEEPSEEK_API_KEY=your-deepseek-key-here
```

---

## Usage

### Command Line Interface

```bash
geoMX-extract --mode [factor|ontology|both] --gsm-ids GSM_IDS_INPUT --gsm-to-gse GSM_TO_GSE_FILE --gsm-paths GSM_PATHS_FILE --gse-paths GSE_PATHS_FILE [--model MODEL] [--output OUTPUT_FILE] [--verbose]
```

#### Example Usage

```bash
# Extract both factors and ontologies
geoMX-extract --mode both \
  --gsm-ids gsm_ids.json \
  --gsm-to-gse mappings/gsm_to_gse.json \
  --gsm-paths mappings/gsm_paths.json \
  --gse-paths mappings/gse_paths.json \
  -o results.json

# Use Anthropic Claude
geoMX-extract --mode both \
  --gsm-ids gsm_ids.json \
  --gsm-to-gse mappings/gsm_to_gse.json \
  --gsm-paths mappings/gsm_paths.json \
  --gse-paths mappings/gse_paths.json \
  --model anthropic:claude-sonnet-4-5-20250929
```

### Python Interface

```python
from CistromeMetaX import meta_extract_factors_and_ontologies
import json

result = meta_extract_factors_and_ontologies(
    gsm_ids_input="metadata/gsm_ids.json",
    gsm_to_gse_path="metadata/gsm_to_gse.json",
    gsm_paths_path="metadata/gsm_paths.json",
    gse_paths_path="metadata/gse_paths.json",
    model="anthropic:claude-sonnet-4-5-20250929"
)

with open("results.json", 'w') as f:
    json.dump(result, f, indent=4)
```

---

## Input File Structure

CistromeMetaX requires four JSON configuration files:

### 1. GSM IDs File (`gsm_ids.json`)
```json
["GSM1006151", "GSM1007988", "GSM1009641"]
```

### 2. GSM to GSE Mapping (`gsm_to_gse.json`)
```json
{"GSM1006151": ["GSE40970", "GSE40972"], "GSM1007988": ["GSE41048"]}
```

### 3. GSM File Paths (`gsm_paths.json`)
```json
{"GSM1006151": "path/to/GSM1006151.xml"}
```

### 4. GSE File Paths (`gse_paths.json`)
```json
{"GSE40970": "path/to/GSE40970.xml"}
```

---

## Changelog

### Added
- (3/01/26) Multi-model support via LangChain `init_chat_model`
- (5/29/25) Streamlined CLI interface with JSON configuration files

### Changed
- (5/29/25) Renamed package from GEOMetaX to CistromeMetaX

---

## Future Goals

- Async batch processing for large-scale datasets
- Real-time metadata quality assessment
- Extract genetic modifications, drug treatments, antibody information

---

## References

- [NCBI GEO](https://www.ncbi.nlm.nih.gov/geo/)
- [Cistrome Data Browser](https://db3.cistrome.org/browser/)
- [NCBI Gene](https://www.ncbi.nlm.nih.gov/gene/)
- [Harmonizome 3.0](https://maayanlab.cloud/Harmonizome)
- [AnimalTFDB v4.0](https://guolab.wchscu.cn/AnimalTFDB4//#/)
- [Cellosaurus](https://www.cellosaurus.org/)
- [EFO](https://github.com/EBISPOT/efo/)
- [Uberon](https://obophenotype.github.io/uberon/)

---

## Support

For issues with the original CistromeMetaX: npiccaro [dot] business [at] gmail [dot] com.
For issues specific to GEOMetaX: https://github.com/grandrews7/GEOMetaX/issues
