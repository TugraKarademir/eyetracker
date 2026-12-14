@echo off
rem DersNabzi sunucusunu baslatir (cift tikla). Kapatmak icin bu pencereyi kapatin ya da Ctrl+C.
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo HATA: Python bulunamadi. Python kurulu ve PATH'te olmali.
  pause
  exit /b 1
)

set PORT=8030
set HTTPS_PORT=8443

if exist "sinif\sertifika.pem" if exist "sinif\anahtar.pem" (
  echo DersNabzi sunucusu baslatiliyor...
  echo   Bu bilgisayardan:   http://localhost:%PORT%
  echo   Ogrenci bilgisayarlari: https://161.9.188.177:%HTTPS_PORT%
  echo   ODAK sayfasi:       https://161.9.188.177:%HTTPS_PORT%/odak.html
  echo.
  python server.py --port %PORT% --host 0.0.0.0 --https-port %HTTPS_PORT% --cert sinif\sertifika.pem --key sinif\anahtar.pem
) else (
  echo UYARI: sinif\sertifika.pem / anahtar.pem yok; yalniz HTTP ile baslatiliyor.
  echo   Bu bilgisayardan: http://localhost:%PORT%
  echo.
  python server.py --port %PORT% --host 0.0.0.0
)

echo.
echo Sunucu durdu.
pause
