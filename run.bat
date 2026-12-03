@echo off
setlocal
pushd "%~dp0" || exit /b 1
title Vagen-match dev server

echo.
echo  Starter Vagen-match (DEV MODE - ingen database nodvendig)...
echo  Apne nettleseren og ga til: http://127.0.0.1:5000
echo.
echo  Trykk CTRL+C for a stoppe serveren.
echo.

set "DEV_MODE=1"
set "DEBUG=1"
uv run --locked app.py

set "VAGEN_EXIT_CODE=%ERRORLEVEL%"
popd
exit /b %VAGEN_EXIT_CODE%
