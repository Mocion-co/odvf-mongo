## Description

This script is a command-line client for MongoDB written in Python. It allows connecting to a MongoDB database, executing queries in JSON format, and returning results in different formats: JSON, CSV, or table.
It is designed to interact with MongoDB directly from the terminal without using graphical interfaces.

## How it works
The script connects to a MongoDB server using parameters provided via command line.
It supports two ways to pass the query:

    Using the -q option with the JSON query.

    Using a pipe (echo) to send the query through standard input.

Results can be displayed in JSON, CSV, or a readable table format.

## Sample data in MongoDB

To test the connector, the following example data can be inserted into the site_metrics database and the site_metrics collection:

[
{ "fecha": "2025-07-01", "metric_name": "Visitas", "metric_value": 150, "url": "/home", "prioridad": 1 },
{ "fecha": "2025-07-01", "metric_name": "Compras", "metric_value": 12, "url": "/checkout", "prioridad": 2 },
{ "fecha": "2025-07-01", "metric_name": "Acceso a Blog", "metric_value": 40, "url": "/blog", "prioridad": 3 },
{ "fecha": "2025-07-01", "metric_name": "Acceso a WhatsApp", "metric_value": 8, "url": "/contact", "prioridad": 4 },
{ "fecha": "2025-07-02", "metric_name": "Visitas", "metric_value": 200, "url": "/home", "prioridad": 1 },
{ "fecha": "2025-07-02", "metric_name": "Compras", "metric_value": 20, "url": "/checkout", "prioridad": 2 },
{ "fecha": "2025-07-02", "metric_name": "Acceso a Blog", "metric_value": 55, "url": "/blog", "prioridad": 3 },
{ "fecha": "2025-07-02", "metric_name": "Acceso a WhatsApp", "metric_value": 10, "url": "/contact", "prioridad": 4 }
]

Requirements

    Python 3.7 or later

    Install the pymongo library:

pip install pymongo

    MongoDB server running:

sudo systemctl start mongod

Basic usage

python3 mongo-request.py \
--host 127.0.0.1 \
--port 27017 \
--database site_metrics \
--collection site_metrics \
-q '{"metric_name": "Visitas"}' \
-f table

Parameters:
--host → MongoDB host IP or hostname
--port → Connection port (default 27017)
--database → Database name
--collection → Collection name
-q → Query in JSON format
-f → Output format (json, csv, table)

Example using pipe

echo '{ "metric_name": "Visitas" }' | python3 mongo-request.py \
--host 127.0.0.1 \
--port 27017 \
--database site_metrics \
--collection site_metrics \
-f table

Here, echo sends the JSON query through standard input, and the script interprets it as the query to execute.

Additional examples

Fetch all documents:

echo '{}' | python3 mongo-request.py \
--host 127.0.0.1 \
--port 27017 \
--database site_metrics \
--collection site_metrics \
-f table

Filter by priority 1:

echo '{ "prioridad": 1 }' | python3 mongo-request.py \
--host 127.0.0.1 \
--port 27017 \
--database site_metrics \
--collection site_metrics \
-f table

Export results to CSV:

echo '{ "metric_name": "Compras" }' | python3 mongo-request.py \
--host 127.0.0.1 \
--port 27017 \
--database site_metrics \
--collection site_metrics \
-f csv > compras.csv