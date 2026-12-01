# Albert

> A local AI assistant exploring **speculative retrieval** with agentic tool use:
> using a lightweight planning step to predict what external context an LLM will need and retrieve it before the main generation step.


Albert is a personal AI system built around local LLM inference
with llama.cpp. It combines conversational AI with optional
retrieval from a personal knowledge base and the web.

The Normal and Advanced pipelines use a lightweight planning step to predict which context will help and retrieve it before answer generation. Advanced mode also lets the model call retrieval tools in an agent loop.

The goal is to reduce the latency introduced by retrieval while preserving
the benefits of tool-augmented generation.

https://github.com/user-attachments/assets/15d56572-3b63-46e9-aa93-aca2dd95fc2b

## Architecture
```
                         ┌──────────────────┐
                         │   Browser UI     │
                         │  Chat / Voice    │
                         └────────┬─────────┘
                                  │
                    ┌─────────────▼─────────────┐
                    │       Chat Proxy          │
                    │   OpenAI-compatible API   │
                    └─────────────┬─────────────┘
                                  │
                         ┌────────▼────────┐
                         │     Planner     |
                         │   (speculative  |
                         |    retrieval)   |
                         └───┬────────┬────┘
                             │        │
                    ┌────────▼───┐ ┌──▼───────────────────┐
                    │ Diary / RAG│ │       Web Search     │
                    │FAISS+Rerank│ │ Brave/Firecrawl +    │
                    │            │ │     fastCRW          │
                    └──────┬─────┘ └──────┬───────────────┘
                           │              │
                           └───────┬──────┘
                                   ▼
                          ┌────────────────┐
                          │   llama.cpp    │
                          │   Local LLM    │
                          └────────────────┘
```
The chat API, browser UI, retrieval models, and llama.cpp have independent lifecycles. The API starts without a running llama.cpp server and reports model availability through `/health`; chat requests return `503` until the configured model endpoint is available. The planner and agent loop use the configured model endpoint. The voice proxy sends transcripts to the chat API through the Fast pipeline.

## Chat pipelines

Requests to `POST /v1/chat/completions` accept a `pipeline` value. The default is `normal`.

- **Normal** runs the planner to select diary and web searches, adds retrieved context to the prompt, then requests an answer from the model.
- **Fast** skips planning and retrieval and disables model thinking. Voice requests use this pipeline.
- **Advanced** runs the same speculative retrieval as Normal, then gives the model a bounded tool-calling loop. The model can call `search_diary` and `web_search`, use their results in later turns, and continue until it produces a final answer. The limits are configurable in `backend/manager/config.json`; the checked-in defaults allow four tool rounds, three calls per round, and two concurrent calls.

## Speculative Retrieval

The core idea is to perform retrieval speculatively, before the main
generation model begins answering.

For Normal and Advanced requests, a lightweight planner call selects the diary and web queries that are likely to help and decides whether additional model reasoning is needed. If the planner prompt exceeds the configured `max_planner_prompt_length`, planning and retrieval are skipped. Advanced mode can still use its tool loop after this limit is reached.

Retrieved content is then embedded into the main model's context before generation begins.


In testing on compute-limited hardware, this approach reduced the time to first useful token by up to 50%.
Tests were done on a variety of RAG and Web retrieval prompts of varying length : for short requests requiring simple retrieval, time to first useful token dropped by 50% with no quality degradation. On longer prompts the speed overhead slowly fades out, due to prompt processing speed. Depending on your hardware, speculative retrieval becomes slower than base with very long contexts. Test for your system and set `max_planner_prompt_length` to disable the planner on long requests.

## Known project status : 🚧 Active development

This repository represents a working personal system with components at different maturity levels. Local machine paths, non-included data/model artifacts, optional service dependencies, and the lack of a consolidated install workflow mean another person will need to adapt configuration and prepare assets before running it. The browser UI is more self-contained than the backend. The project is published for review and continued development, not presented as a polished general-purpose installer.


## What it does

- Exposes an OpenAI-compatible `POST /v1/chat/completions` endpoint with streamed responses.
- Offers Normal, Fast, and Advanced chat pipelines; see [Chat pipelines](#chat-pipelines) for how they differ.
- Lets a planner decide whether a request needs diary context, web context, and/or additional model reasoning.
- Retrieves relevant diary entries from a SQLite database and FAISS index, with metadata summaries, person profiles, and reranking.
- Searches with Brave Search when `BRAVE_API_KEY` is configured, or falls back to Firecrawl Search when it is not. Albert fetches page content locally through fastCRW, then chunks and reranks it for model context.
- Provides a dependency-free browser UI with Markdown rendering, conversation history in browser `localStorage`, editable/regeneratable messages, a persistent system prompt, activity status, and cancellation of generation.
- Provides an optional hold-to-speak voice interface. It streams microphone audio to a local realtime speech-to-text service, sends final transcripts through the Fast chat pipeline, and streams generated speech back to the browser.


## Repository layout

```
frontend/
  static/        Browser UI assets (HTML, CSS, and JavaScript)
backend/
  manager/       Chat API, planner, configuration, and retrieval orchestration
  diary/         Diary data preparation and retrieval
  web/
    gateway.py   HTTP/SSE gateway that serves the frontend and forwards chat requests
    search/      Brave and Firecrawl search, page fetching, chunking, and web reranking
    fastcrw/     fastCRW renderer configuration used by web retrieval
  audio/         Optional WebSocket voice proxy and Supertonic streaming integration
```

The active voice entry point is `backend/audio/voice_proxy.py`.

## Services and ports

| Component | Default port | Role |
| --- | ---: | --- |
| llama.cpp | `8081` | External OpenAI-compatible model server |
| Chat proxy | `9000` | OpenAI-compatible chat API and shared orchestration |
| fastCRW | `3001` | Local webpage scraping service used by web retrieval |
| Realtime STT | `8080` | Local speech recognition service used by voice |
| Voice proxy | `9100` | Browser WebSocket, chat streaming, and TTS adapter |
| Web UI | `3000` | Browser app and same-origin API gateway |

STT and llama.cpp are external programs; their implementations are not included here.

## Requirements and current setup limits

The current checkout does not include a dependency lockfile or a turnkey installer. `backend/manager/requirements.txt` contains the base API dependencies; optional retrieval, web, voice, and offline diary features need their additional packages and assets. The appropriate llama.cpp build, model weights, diary data/index, and realtime STT assets must be provided separately. Install the base Python packages from the repository root with:

```bash
python3 -m pip install -r backend/manager/requirements.txt
```

The memory reranker is configured to use CUDA, so install a PyTorch build compatible with your CUDA setup if the default `torch` package does not support your GPU.

The backend and browser UI can start without llama.cpp. Diary embedder and reranker models are initialized automatically during API startup. If their local model or diary index artifacts are missing, the API reports diary retrieval as unavailable and remains online. Before enabling each feature, prepare its assets:

1. Python and the dependencies required by the modules you enable.
2. A compatible llama.cpp build with `llama-server` and the configured Qwen 3.6 35B A3B model and chat template.
3. Diary runtime artifacts expected by `backend/diary/memory_retriever.py`: an existing `LJDB_FR.db` SQLite database with an `entries` table (`id`, `entry_date`, and `text`), `memory.index`, `memory_mapping.json`, the embedding model available locally, and any profiles used by your data.
4. At least one web search API key and a running fastCRW service. Set `BRAVE_API_KEY` to use Brave Search; when it is absent, Albert uses Firecrawl Search and needs `FIRECRAWL_API_KEY`. Keys can also be set in `backend/manager/config.json` under `web.brave_api_key` and `web.firecrawl_api_key`; environment variables take precedence. The fastCRW endpoint defaults to `http://127.0.0.1:3001` and can be changed with `FASTCRW_URL`. If neither key is configured, planner requests requiring web retrieval will return no web results.
5. For voice only: the realtime STT service and the Supertonic 3 model/voice assets. Download the assets into the `backend/audio/tts/` folder; the configured model directory is `backend/audio/tts/assets/`.

`backend/manager/config.json` is the central configuration file for model endpoints, ports, pipeline limits, web search, voice, and TTS. Each pipeline can set `max_planner_prompt_length`, measured in characters. The checked-in Normal value is `50000`; a Normal planner prompt longer than that bypasses the planner and retrieval. Fast is configured with `0` and always bypasses the planner independently of that limit. The checked-in Brave and Firecrawl keys are placeholders; configure the provider you intend to use with a real key. Brave is preferred whenever its key is set, and Firecrawl is used when the Brave key is empty. The llama.cpp endpoint is set to `127.0.0.1:8081` by default. Change these settings for your machine. The diary retriever expects its database and generated index files under `backend/diary/`; those data files are not included in this checkout.

Diary databases, indexes, profiles, model files, and API keys are private/local data.

## Running the services

Run the API and frontend gateway as separate processes from the repository root. For local use, `run.py` starts and supervises both while keeping them in separate processes:

```bash
python run.py
```

Both start without llama.cpp; chat requests become available when the configured model endpoint responds. The API also warms the diary embedder and rerankers at startup. To run them under separate service managers, use the commands below.

### 1. Start the chat API

```bash
uvicorn backend.manager.proxy:app --host 127.0.0.1 --port 9000
```

The proxy reads `backend/manager/config.json` and accepts requests on `127.0.0.1:9000`. Check `http://127.0.0.1:9000/health` for API, model, and retrieval readiness. A missing model does not stop the API; chat requests return an actionable `503` response until llama.cpp is running.

### 2. Start the browser UI

In another terminal:

```bash
python3 -m backend.web.gateway
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000). The gateway serves `frontend/static` and forwards `/api/chat` requests to the API at `127.0.0.1:9000`. Set `ALBERT_WEB_HOST`, `ALBERT_WEB_PORT`, or `ALBERT_PROXY_URL` to override its bind address, port, or API endpoint.

### 3. Start voice (optional)

Start the realtime speech-to-text server separately. The voice proxy documents this example:

```bash
nemo-speech serve --asr-model nemotron-3.5
```

Then, in another terminal:

```bash
python3 -m backend.audio.voice_proxy
```

The voice service reads its STT, chat, TTS, and port settings from `backend/manager/config.json`. Download the Supertonic 3 model and voice assets into `backend/audio/tts/assets/` before starting the proxy; the directory is not included in the repository. Voice uses the Fast pipeline and French voice instructions.

## Chat API

The main endpoint is `POST /v1/chat/completions`. It accepts an OpenAI-style `messages` array and supports `pipeline: "normal"`, `"fast"`, or `"advanced"`. The default is normal. Responses are streamed as server-sent events when `stream` is true.

Example:

```bash
curl -N http://127.0.0.1:9000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "gpt",
    "pipeline": "normal",
    "stream": true,
    "messages": [{"role": "user", "content": "Hello, Albert."}]
  }'
```

The stream contains OpenAI-compatible model chunks and Albert status events for stages such as planning, diary retrieval, web retrieval, reranking, thinking, and generation. The UI understands those status events and displays them in its activity timeline. The proxy also exposes `/v1/models` and `/health`.

The browser app stores conversations and its selected pipeline/system prompt in that browser's local storage. They are not stored by a server-side conversation database. Chat messages are sent to the local chat API; if web retrieval is selected, queries go through Brave Search or the Firecrawl fallback, and retrieved pages are fetched locally by fastCRW for context.

## Diary data preparation

Diary preparation assumes that `backend/diary/LJDB_FR.db` already exists and contains an `entries` table with `id`, `entry_date`, and `text` columns. The repository includes metadata extraction and FAISS embedding/index generation; it does not include a parser that imports diary text into SQLite. The scripts use paths relative to their package directory. Run the available preparation commands with:

```bash
python3 -m backend.diary.metadata   # extract structured metadata for entries
python3 -m backend.diary.embeddings # create FAISS index and vector mapping
```

Metadata extraction reads the existing SQLite database and requires a running compatible local model. Embedding generation reads the entries and metadata from that database and needs the required embedding/FAISS packages and local embedding model. The database and generated diary artifacts are not included in this checkout.

## Voice protocol

The browser sends mono PCM16 little-endian audio frames and JSON control messages (`start`, `end`, and `ping`) to the voice proxy. The proxy forwards audio to the configured STT WebSocket. It forwards partial and final transcripts to the UI, sends final text to `/v1/chat/completions` with `pipeline="fast"`, and returns assistant text plus streamed mono PCM16 little-endian audio frames. The `audio_start` event includes the output sample rate and format. On plain HTTP localhost the UI connects directly to port `9100`.

## Development and verification

The current checkout does not include an automated test suite.

## License

No license is currently specified for this repository.
