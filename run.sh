#!/bin/bash

source ./venv/bin/activate
source .env

waitress-serve --host=0.0.0.0 --port="$PORT" --call app:create_app
