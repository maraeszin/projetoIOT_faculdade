@echo off
chcp 65001 >nul
title PontoIoT - Sistema de Ponto Eletrônico
echo.
echo  =====================================================
echo    SISTEMA DE PONTO ELETRÔNICO - IoT e Facial
echo  =====================================================
echo.
echo  Iniciando servidor Flask...
echo  Acesse: http://localhost:5000
echo  Login: admin / admin123
echo.
echo  Para encerrar, pressione CTRL+C
echo  =====================================================
echo.
cd /d "%~dp0"
python app.py
pause
