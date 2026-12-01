#!/usr/bin/env python3

import json
import os
from pathlib import Path

from .model_connection import ModelConnection

CONFIG_FILE = Path(__file__).parent / "config.json"


def load_config():

    with CONFIG_FILE.open("r", encoding="utf-8") as f:
        config = json.load(f)

    config["model"]["base_url"] = os.environ.get(
        "ALBERT_MODEL_URL",
        config["model"]["base_url"],
    )
    config["model"]["name"] = os.environ.get(
        "ALBERT_MODEL_NAME",
        config["model"]["name"],
    )
    return config


config = load_config()

manager = ModelConnection(config["model"])
