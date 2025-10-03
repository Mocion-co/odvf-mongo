#!/usr/bin/env python3
"""
MongoDB Command Line Client
A simple CLI tool to execute MongoDB queries and return formatted results.

Usage:
    python3 connector.py --host HOST --port PORT --database DB --collection COLLECTION [-u USER] [-p PASSWORD] [-q QUERY] [-f FORMAT]

Examples:
    python3 connector.py --host 127.0.0.1 --port 27017 --database testdb --collection users --q '{"edad":{"$gte":30}}'
    echo '{"nombre":"Ana"}' | python3 connector.py --host 127.0.0.1 --port 27017 --database testdb --collection users
"""

import argparse
import sys
import json
import csv
import io
from typing import Dict, Any, Optional, List
from pymongo import MongoClient
from pymongo.errors import PyMongoError


class MongoClientWrapper:
    def __init__(self, host: str, port: int, database: str, collection: str, user: Optional[str] = None, password: Optional[str] = None):
        self.host = host
        self.port = port
        self.database = database
        self.collection_name = collection
        self.user = user
        self.password = password
        self.client = None
        self.collection = None

    def connect(self) -> bool:
        """Establish connection to MongoDB."""
        try:
            if self.user and self.password:
                uri = f"mongodb://{self.user}:{self.password}@{self.host}:{self.port}"
            else:
                uri = f"mongodb://{self.host}:{self.port}"

            self.client = MongoClient(uri)
            self.collection = self.client[self.database][self.collection_name]
            return True
        except PyMongoError as e:
            print(f"Error connecting to MongoDB: {e}", file=sys.stderr)
            return False

    def execute_query(self, query: str) -> Dict[str, Any]:
        """Execute MongoDB find query and return results."""
        if self.collection is None:
            return {"status": "error", "error": "Not connected to MongoDB"}

        try:
            mongo_query = json.loads(query) if query else {}
            results = list(self.collection.find(mongo_query))

            for doc in results:
                doc["_id"] = str(doc["_id"])  # Convert ObjectId to string for JSON

            return {
                "status": "success",
                "query": mongo_query,
                "rows_returned": len(results),
                "data": results,
                "columns": list(results[0].keys()) if results else []
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "query": query}


class OutputFormatter:
    @staticmethod
    def format_json(data: Dict[str, Any], pretty: bool = False) -> str:
        return json.dumps(data, indent=2 if pretty else None, default=str)

    @staticmethod
    def format_csv(data: Dict[str, Any]) -> str:
        if data.get("status") != "success" or not data.get("data"):
            return OutputFormatter.format_json(data)

        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=data["columns"])
        writer.writeheader()
        writer.writerows(data["data"])
        return output.getvalue()

    @staticmethod
    def format_table(data: Dict[str, Any]) -> str:
        if data.get("status") != "success" or not data.get("data"):
            return OutputFormatter.format_json(data, pretty=True)

        columns = data["columns"]
        rows = data["data"]
        widths = {col: len(str(col)) for col in columns}

        for row in rows:
            for col in columns:
                widths[col] = max(widths[col], len(str(row.get(col, ""))))

        result = []
        header = " | ".join(str(col).ljust(widths[col]) for col in columns)
        result.append(header)
        result.append("-" * len(header))

        for row in rows:
            row_str = " | ".join(str(row.get(col, "")).ljust(widths[col]) for col in columns)
            result.append(row_str)

        result.append("")
        result.append(f"Rows returned: {data['rows_returned']}")
        return "\n".join(result)


def read_from_stdin() -> Optional[str]:
    """Read query from stdin if available."""
    if not sys.stdin.isatty():
        return sys.stdin.read().strip()
    return None


def main():
    parser = argparse.ArgumentParser(description="MongoDB Command Line Client")
    parser.add_argument("--host", required=True, help="MongoDB host")
    parser.add_argument("--port", type=int, default=27017, help="MongoDB port (default: 27017)")
    parser.add_argument("--database", required=True, help="MongoDB database name")
    parser.add_argument("--collection", required=True, help="MongoDB collection name")
    parser.add_argument("-u", "--user", help="MongoDB username (optional)")
    parser.add_argument("-p", "--password", help="MongoDB password (optional)")
    parser.add_argument("-q", "--query", help="MongoDB query in JSON format")
    parser.add_argument("-f", "--format", choices=["json", "csv", "table"], default="json", help="Output format")
    parser.add_argument("--pretty", action="store_true", help="Pretty print JSON")

    args = parser.parse_args()

    query = args.query or read_from_stdin() or "{}"

    client = MongoClientWrapper(args.host, args.port, args.database, args.collection, args.user, args.password)
    if not client.connect():
        sys.exit(1)

    try:
        result = client.execute_query(query)
        formatter = OutputFormatter()

        if args.format == "json":
            output = formatter.format_json(result, args.pretty)
        elif args.format == "csv":
            output = formatter.format_csv(result)
        else:
            output = formatter.format_table(result)

        print(output)

        if result.get("status") == "error":
            sys.exit(1)
    finally:
        if client.client:
            client.client.close()


if __name__ == "__main__":
    main()
