FROM mcr.microsoft.com/playwright/python:v1.64.1-noble
WORKDIR /app
RUN pip install --no-cache-dir playwright==1.64.1 "psycopg[binary]==3.3.9"
COPY worker.py local_worker.py test_worker.py /app/
USER pwuser
CMD ["python","local_worker.py","monitor"]
