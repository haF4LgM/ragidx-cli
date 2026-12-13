# ragidx-cli

A small keyword search index for local notes. Notes are stored in SQLite with their term counts, and queries are ranked with a simple TF-IDF score. The project stays on the Python standard library so it is easy to read and change.

## Quick start

```sh
python -m ragidx build notes/ --db idx.db
python -m ragidx query 'ssh config' --db idx.db --top 3
```

Notes can be `.md`, `.txt`, or `.rst` files. A query prints the relative path, title, score, and a short snippet.

Run the tests with:

```sh
python -m unittest discover -s tests
```
