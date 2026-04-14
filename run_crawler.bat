@echo off
cd /d "C:\Semester 6\Basis Data Awan\UCP1"
echo [%date% %time%] Starting Crawler... >> crawler_log.txt
"C:\Python313\python.exe" crawling.py >> crawler_log.txt 2>&1
echo [%date% %time%] Crawler Finished. >> crawler_log.txt
echo --------------------------------- >> crawler_log.txt
