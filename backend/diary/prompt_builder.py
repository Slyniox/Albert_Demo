###############################################################################

from threading import RLock
from copy import deepcopy
import os

retriever = None
embedder = None
_retriever_lock = RLock()
_retrieval_status = {
    "state": "not_started",
    "error": None,
    "embedder": {"state": "not_started", "error": None},
    "reranker": {"state": "not_started", "error": None},
    "index": {"state": "not_started", "error": None},
}


def initialize_retriever():
    """Load diary embedding and reranking models during backend startup."""
    global embedder, retriever

    with _retriever_lock:
        if _retrieval_status["state"] in ("ready", "unavailable"):
            return deepcopy(_retrieval_status)

        _retrieval_status["state"] = "starting"
        # These models are configured as local runtime assets. Keep warmup
        # predictable and avoid network retries when a checkout is offline.
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

        # Load the reranker and embedder independently so one missing local
        # artifact does not prevent the other configured model from warming.
        try:
            from . import init_reranker as _reranker
        except Exception as exc:
            _retrieval_status["reranker"] = {"state": "unavailable", "error": str(exc)}
        else:
            _retrieval_status["reranker"] = {"state": "ready", "error": None}

        try:
            from sentence_transformers import SentenceTransformer
            from .memory_retriever import MODEL_NAME

            print("Loading Qwen 0.6B embedder...")
            embedder = SentenceTransformer(
                MODEL_NAME,
                local_files_only=True,
                device="cpu",
                model_kwargs={"dtype": "float16"},
            )
            print("Qwen 0.6B embedder loaded.")
        except Exception as exc:
            _retrieval_status["embedder"] = {"state": "unavailable", "error": str(exc)}
        else:
            _retrieval_status["embedder"] = {"state": "ready", "error": None}

        if embedder is not None:
            try:
                from .memory_retriever import MemoryRetriever

                retriever = MemoryRetriever(embedding_model=embedder)
            except Exception as exc:
                _retrieval_status["index"] = {"state": "unavailable", "error": str(exc)}
            else:
                _retrieval_status["index"] = {"state": "ready", "error": None}

        if retriever is not None and _retrieval_status["reranker"]["state"] == "ready":
            _retrieval_status.update(state="ready", error=None)
            print("[Albert] Diary retrieval is ready.")
        else:
            errors = [
                item["error"]
                for key, item in _retrieval_status.items()
                if key in ("embedder", "reranker", "index") and item["error"]
            ]
            _retrieval_status.update(
                state="unavailable",
                error="; ".join(errors) or "required diary assets are unavailable",
            )
            print(f"[Albert] Diary retrieval is unavailable: {_retrieval_status['error']}")

        return deepcopy(_retrieval_status)


def retrieval_status():
    return deepcopy(_retrieval_status)

###############################################################################


def build_memory_context(queries, top_k, max_full_entries, max_summaries):

    if retriever is None:
        status = initialize_retriever()
        if retriever is None:
            raise RuntimeError(
                "Diary retrieval is unavailable: "
                + (status.get("error") or "initialization did not complete")
            )

    result = retriever.retrieve_multiple(queries, top_k, max_full_entries, max_summaries)

    if (
        not result["profiles"]
        and not result["full_entries"]
        and not result["summaries"]
    ):
        return ""

    lines = []

    lines.append("")
    lines.append("===================================================")
    lines.append("LONG-TERM MEMORY")
    lines.append("===================================================")
    lines.append("")
    lines.append(
        "The following information comes from the user's"
    )
    lines.append(
        "personal diary and long-term memory."
    )
    lines.append(
        "Use it if it is relevant."
    )
    lines.append(
        "Ignore it if it is unrelated to the current request."
    )
    lines.append("")

    ###########################################################################
    # Person profiles
    ###########################################################################

    if result["profiles"]:

        lines.append("PERSON PROFILES")
        lines.append("----------------")

        for profile in result["profiles"]:

            lines.append("")
            lines.append(f"## {profile['name']}")
            lines.append(profile["content"])
            lines.append("")

    ###########################################################################
    # Full diary entries
    ###########################################################################

    if result["full_entries"]:

        lines.append("")
        lines.append("MOST RELEVANT DIARY ENTRIES")
        lines.append("--------------------------")

        for entry in result["full_entries"]:

            lines.append("")
            lines.append(f"Date: {entry['date']}")
            lines.append("")
            lines.append(entry["entry"])
            lines.append("")
            lines.append("-" * 60)

    ###########################################################################
    # Summaries
    ###########################################################################

    if result["summaries"]:

        lines.append("")
        lines.append("RELATED MEMORIES")
        lines.append("----------------")

        for memory in result["summaries"]:

            metadata = memory.get("metadata") or {}

            lines.append("")
            lines.append(
                f"Date: {memory['date']}"
            )

            ###################################################################
            # Summary
            ###################################################################

            summary = metadata.get("summary")

            if summary:
                lines.append(
                    f"Summary: {summary}"
                )

            ###################################################################
            # People
            ###################################################################

            people = metadata.get("people", [])

            if people:
                lines.append(
                    "People: " + ", ".join(people)
                )

            ###################################################################
            # Places
            ###################################################################

            places = metadata.get("places", [])

            if places:
                lines.append(
                    "Places: " + ", ".join(places)
                )

            ###################################################################
            # Projects
            ###################################################################

            projects = metadata.get("projects", [])

            if projects:
                lines.append(
                    "Projects: " + ", ".join(projects)
                )

            ###################################################################
            # Companies
            ###################################################################

            companies = metadata.get("companies", [])

            if companies:
                lines.append(
                    "Companies: " + ", ".join(companies)
                )

            ###################################################################
            # Goals
            ###################################################################

            goals = metadata.get("goals", [])

            if goals:
                lines.append(
                    "Goals: " + ", ".join(goals)
                )

            ###################################################################
            # Emotions
            ###################################################################

            emotions = metadata.get("emotions", [])

            if emotions:
                lines.append(
                    "Emotions: " + ", ".join(emotions)
                )

            ###################################################################
            # Events
            ###################################################################

            events = metadata.get("events", [])

            if events:

                lines.append("Events:")

                for event in events:
                    lines.append(
                        f"  • {event}"
                    )

            lines.append("")
            lines.append("-" * 60)

    ###########################################################################
    # Return final context
    ###########################################################################

    return "\n".join(lines)
