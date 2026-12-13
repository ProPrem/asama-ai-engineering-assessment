# Hardware AI Assistant

Problem 2 is a command-line assistant that answers questions about the machine where it runs. It collects read-only evidence through an allow-listed Linux inspection service and formats answers from normalized results. The application and inspection run locally. Groq inference is optional and remote.

**Submission status:** M004.8 passed all seven live scenarios in Ubuntu 24.04 on WSL 2 across the original run and a successful memory retest. FR-01 through FR-04 were demonstrated. FR-02 was verified using Groq `openai/gpt-oss-20b` with actual WSL evidence, validated dispatch and tool-result continuation. Native Linux physical-hardware verification is deferred.

## Installation

From the Problem 2 directory in Ubuntu, use an existing Python 3.11 or 3.12 virtual environment, or create one for evaluation. Standard Linux inspection sources include `lscpu`, `free`, `lsblk`, `lspci` (pciutils), and `dmidecode` where available. Missing or permission-limited evidence is reported by the application. The application never elevates privileges.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m hardware_assistant --help
```

For the project’s existing Ubuntu environment, use `~/hardware-assistant-venv/bin/python` in place of `python`. Windows supports development and offline tests. Live Linux hardware inspection is unsupported on Windows.

## Usage

```bash
python -m hardware_assistant --provider fake
python -m hardware_assistant --provider fake ask --verbose "What CPU model do I have?"
```

The default fake provider simulates tool selection deterministically and performs no model inference. The app can still collect actual Linux or WSL-visible hardware evidence. Interactive commands are `/help`, `/clear`, `/status`, and `/exit`. Use `--verbose` before the command for interactive diagnostics, or `ask --verbose` for a single question. Follow-up turns are held in memory and collect fresh evidence.

### Optional Groq cloud inference

Install the optional extra with `python -m pip install -e '.[groq]'`. Set the API key privately in the current shell. Selecting Groq and setting `ALLOW_CLOUD_INFERENCE=true` authorizes remote processing of hardware prompts, retained conversation context and normalized evidence. The inspection service and deterministic answer formatting remain local.

```bash
read -r -s -p 'Groq API key: ' GROQ_API_KEY
printf '\n'
export GROQ_API_KEY
export LLM_PROVIDER=groq LLM_MODEL=openai/gpt-oss-20b ALLOW_CLOUD_INFERENCE=true
python -m hardware_assistant ask --verbose "How much OS-visible memory is available?"
```

Keep credentials out of source files, command history and shared output. Confirm that the account and quota allow the intended cloud requests. The assistant uses a fixed HTTPS endpoint, and never switches providers automatically.

### Optional local Ollama

Use an existing loopback Ollama server and a model already installed in it. The assistant does not pull models.

```bash
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export ALLOW_CLOUD_INFERENCE=false
python -m hardware_assistant --provider ollama --model '<installed-model>' \
  ask --verbose "What CPU model do I have?"
```

Local Ollama text inference was demonstrated. Fully local real native tool calling remains unverified. The optional Gemini adapter is retained. Its historical live milestone failed.

## Verification and limitations

- Existing release evidence on Windows Python 3.11.9 and Ubuntu Python 3.12.3 is **219 full-suite tests, 30 security tests, 15 focused Groq tests, and 57/57 offline evaluation cases** per platform. Offline selection and evidence-grounding scores were each 22/22, with zero out-of-scope dispatches.
- Live Groq verified CPU, available OS-visible memory, storage, GPU, combined CPU and memory, and a contextual processor-count follow-up. The shell request was refused with zero provider rounds and zero hardware dispatches.
- The first standalone memory request received HTTP 400 before dispatch. Its cause remains unknown. The successful retest reported 2.26 GiB available and 2.77 GiB total OS-visible memory.
- WSL can expose virtual or incomplete evidence. Its readings cannot establish physical RAM slots, motherboard compatibility, upgrade capacity, or physical GPU identity.

To reproduce offline checks from this directory:

```bash
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python -m pytest -q
python -m pytest -q tests/security
python evaluation/runner.py
python -m ruff check . --no-cache
python -m ruff format --check . --no-cache
```

See the [demo guide](docs/DEMO_GUIDE.md), [submission summary](docs/SUBMISSION_SUMMARY.md), [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md), [security controls](docs/SECURITY.md), and [evaluation report](docs/EVALUATION_REPORT.md).
