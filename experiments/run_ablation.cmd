@echo off
rem Ablation runs only (migration learning on/off). ResNet18 already finished.
setlocal
set "PY=E:\pyenv\shian\Scripts\python.exe"
set "DATA=E:\datasets\shian"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
set "OMP_NUM_THREADS=2"
pushd "%~dp0.."
if not exist "experiments\logs" mkdir "experiments\logs"

echo [1/2] mobilenet_v3_small scratch (6 epochs)
"%PY%" -u train.py --data "%DATA%" --arch mobilenet_v3_small --epochs 6 --no-pretrained --freeze-epochs 0 --no-balanced --batch-size 8 --img-size 224 --workers 0 --out runs\mobilenet_v3_small-scratch > "experiments\logs\mobilenet_v3_small-scratch.log" 2>&1
if errorlevel 1 goto :fail

echo [2/2] mobilenet_v3_small pretrained (6 epochs)
"%PY%" -u train.py --data "%DATA%" --arch mobilenet_v3_small --epochs 6 --freeze-epochs 2 --batch-size 8 --img-size 224 --workers 0 --out runs\mobilenet_v3_small-pretrained6 > "experiments\logs\mobilenet_v3_small-pretrained6.log" 2>&1
if errorlevel 1 goto :fail

echo [ABLATION DONE]
popd
exit /b 0

:fail
echo [FAILED] see experiments\logs
popd
exit /b 1
