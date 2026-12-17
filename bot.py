name: Chai Misskey Bot

on:
  schedule:
    # 毎時 5分, 20分, 35分, 50分 に自動実行（00分・15分よりGitHubの混雑を避けやすく安定します）
    - cron: '5,20,35,50 * * * *'
  push:
    branches:
      - main
      - master
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: chai-bot-execution
  cancel-in-progress: false

jobs:
  run-bot:
    runs-on: ubuntu-latest
    timeout-minutes: 5

    steps:
      - name: Checkout repository
        uses: actions/checkout@v6

      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: '3.12'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install requests

      - name: Run Chai Bot
        env:
          MISSKEY_TOKEN: ${{ secrets.MISSKEY_TOKEN }}
        run: python bot.py
