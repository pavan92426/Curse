Set-Location "$PSScriptRoot\..\frontend"
$env:BUCKWISE_API_URL = if ($env:BUCKWISE_API_URL) { $env:BUCKWISE_API_URL } else { "http://127.0.0.1:8000/api/v1" }
streamlit run streamlit_app.py --server.port 8501
