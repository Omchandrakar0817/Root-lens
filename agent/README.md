# RootLens monitoring agent

The single-file agent reports real CPU, memory, disk, network counters, host uptime, and top process metrics. It does not contain a token or a production backend URL.

## Install and run on Windows

```powershell
py -m pip install --user psutil httpx
$env:ROOTLENS_API_URL = 'http://localhost:8000/api/v1/agents/ingest'
py .\rootlens_monitoring_agent.py
```

## Install and run on Linux

```bash
python3 -m pip install --user psutil httpx
export ROOTLENS_API_URL='http://localhost:8000/api/v1/agents/ingest'
python3 ./rootlens_monitoring_agent.py
```

Download the Python file from a website's **Download agent** action. Set `ROOTLENS_API_URL` to the production backend's `/api/v1/agents/ingest` URL when running outside local development. Production URLs must use HTTPS.

Create an agent in RootLens, then enter its one-time token at the hidden prompt when the script starts. Tokens are never written to the downloaded file or saved in shell history. Use a distinct agent name for each host; revoke or rotate credentials from **Server monitoring**. The default sample interval is 60 seconds.
