"""This file is copied into an otherwise empty local Dag bundle."""
import os
from airflow.sdk import DAG, get_current_context, task


@task
def fit(model):
    from comparison.common.jobs import train
    return train(get_current_context()["dag_run"].conf["spec"], model)


with DAG("mnist_training", schedule=None, catchup=False,
         max_active_tasks=int(os.environ.get("MNIST_AIRFLOW_SLOTS", "2"))) as dag:
    fit.override(task_id="linear")(0)
    fit.override(task_id="mlp")(1)
