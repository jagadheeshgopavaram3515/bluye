# Bluye — Final File Tree (`D:\Bluye`)

96 files. `data/{memory_store,cache,logs}` are empty at rest (runtime state).
Legend: ● copied+rebranded from Jarvis V2 · ◆ new scaffold · ○ runtime (empty).

```
D:\Bluye\
├── .dockerignore                      ◆
├── backend\
│   ├── .env.example                   ● (rebranded + Bluye block)
│   ├── main.py                        ● → BluyeGUI
│   ├── requirements-assistant.txt     ●
│   ├── run_bluye.bat                  ◆ (sets DATA_DIR=../data)
│   ├── models\
│   │   └── en_GB-alan-medium.onnx(+.json)   ● (Piper voice, 63 MB)
│   ├── assistant\                     ●  THE ENGINE (63 files)
│   │   ├── config.py  __init__.py
│   │   ├── core\   events·pipeline·dispatcher·backchannel·emotion·
│   │   │           humanizer·perf·log·health·resilience·RELIABILITY.md
│   │   ├── audio\  capture·vad·aec
│   │   ├── stt\    recognizer·cloud
│   │   ├── tts\    engine·service
│   │   ├── memory\ engine·episodic·profile·relationship·emotional·working·
│   │   │           projects·vector_index·embeddings·extractor·schema·store·migrate
│   │   ├── llm\    gemini·realtime
│   │   ├── realtime\ manager·providers·extractor·sanitize·summarizer·cache
│   │   ├── tools\  registry·executor·schemas·router·apps·files·browser·README
│   │   ├── commands\ handlers      reminders\ scheduler      gui\ app(BluyeGUI)
│   ├── api\                          ◆ PLACEHOLDER
│   │   ├── fastapi_app.py · websocket.py
│   └── bluye\                        ◆ PLACEHOLDERS
│       ├── dragon_emotion.py · video_state.py · ble.py
│       ├── telemetry.py · navigation.py · android_bridge.py
├── frontend\                          ◆ PLACEHOLDER (dragon dashboard)
│   ├── README.md · index.html
├── docker\                            ◆
│   ├── Dockerfile · docker-compose.yml
├── data\                              ○ runtime state (Bluye's own brain)
│   ├── memory_store\ · cache\ · logs\
├── tests\                             ● (path-fixed to backend/)
│   ├── test_resilience.py · test_tools.py · test_story_pipeline.py
└── docs\
    ├── MIGRATION_REPORT.md · BLUYE_ARCHITECTURE.md ◆
    ├── DOCKER.md · RASPBERRY_PI_READINESS.md · FILE_TREE.md ◆
    └── ARCHITECTURE.md · RELIABILITY.md · TOOLS.md ● (rebranded)
```
