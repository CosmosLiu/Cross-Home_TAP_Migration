@echo off
setlocal
pushd "%~dp0.."
python -B -m migration_web --open
if errorlevel 1 (
  echo Check Python, PyYAML and port 8765. See migration_web\README.md.
  pause
)
popd
