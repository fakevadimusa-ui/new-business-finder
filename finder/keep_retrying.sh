#!/bin/bash
# Keeps rerunning the city-search scraper (it resumes where it left off) until every date window succeeds.
# City sites go down a lot. Run from the repo folder:  nohup caffeinate -is finder/keep_retrying.sh >/dev/null 2>&1 &
cd "$(dirname "$0")/.."
for round in $(seq 1 30); do
  echo "##### ROUND $round $(date)" >> scrape.log
  .venv/bin/python -u finder/scrape_springfield_style.py "$@" >> scrape.log 2>&1
  if [ $? -eq 0 ]; then echo "##### ALL DONE $(date)" >> scrape.log; touch SCRAPE_FINISHED; exit 0; fi
  sleep 600
done
echo "##### GAVE UP after 30 rounds $(date)" >> scrape.log
