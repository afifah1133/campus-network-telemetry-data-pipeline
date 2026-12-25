FROM apache/airflow:2.8.1

COPY src/airflow-requirements.txt /tmp/airflow-requirements.txt

RUN pip install --no-cache-dir \
    "apache-airflow==2.8.1" \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-2.8.1/constraints-3.8.txt" \
    -r /tmp/airflow-requirements.txt
