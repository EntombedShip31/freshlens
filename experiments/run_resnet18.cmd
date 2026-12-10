@echo off
rem ResNet18 contrast run only, tuned for a 15GB RAM box (batch 4, single OMP thread).
setlocal
set "PY=python"
set "DATA=datasets\shian"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
set "OMP_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
pushd "%~dp0.."
if not exist "experiments\logs" mkdir "experiments\logs"
"%PY%" -u train.py --data "%DATA%" --arch resnet18 --epochs 12 --batch-size 4 --img-size 224 --workers 0 --out runs\resnet18-cmp > "experiments\logs\resnet18-cmp.log" 2>&1
if errorlevel 1 goto :fail
echo [RESNET18 DONE]
popd
exit /b 0
:fail
echo [FAILED] see experiments\logs\resnet18-cmp.log
popd
exit /b 1
