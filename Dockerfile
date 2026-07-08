FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config.py constants.py key_manager.py main.py routes.py utils.py ./

CMD ["python", "main.py"]
