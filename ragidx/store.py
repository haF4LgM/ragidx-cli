'''SQLite-backed keyword index for local notes.'''

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Sequence

TOKEN_RE = re.compile(r'[a-z0-9][a-z0-9_-]*')
STOPWORDS = {
    'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'for', 'from',
    'has', 'in', 'is', 'it', 'of', 'on', 'or', 'that', 'the', 'to',
    'was', 'with',
}
NOTE_SUFFIXES = {'.md', '.txt', '.rst'}

SCHEMA = '''
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS postings (
    term TEXT NOT NULL,
    doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    freq INTEGER NOT NULL,
    PRIMARY KEY (term, doc_id)
);
CREATE INDEX IF NOT EXISTS postings_term_idx ON postings(term);
CREATE INDEX IF NOT EXISTS postings_doc_idx ON postings(doc_id);
'''


def tokenize(text: str) -> list[str]:
    '''Lowercase text and return searchable terms.'''
    terms = TOKEN_RE.findall(text.lower())
    return [term for term in terms if len(term) > 1 and term not in STOPWORDS]


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(Path(db_path)))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def reset_index(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute('DELETE FROM postings')
        conn.execute('DELETE FROM documents')


def title_for(path: Path, body: str) -> str:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith('# '):
            return stripped[2:].strip() or path.stem
    return path.stem.replace('-', ' ').replace('_', ' ')


def collect_notes(root: str | Path) -> list[tuple[str, str, str]]:
    '''Return (relative path, title, body) for supported note files.'''
    root_path = Path(root)
    if not root_path.exists():
        raise FileNotFoundError(f'notes directory not found: {root_path}')
    if not root_path.is_dir():
        raise NotADirectoryError(f'notes path is not a directory: {root_path}')

    notes: list[tuple[str, str, str]] = []
    for path in sorted(root_path.rglob('*')):
        if not path.is_file() or path.suffix.lower() not in NOTE_SUFFIXES:
            continue
        body = path.read_text(encoding='utf-8', errors='replace')
        rel = path.relative_to(root_path).as_posix()
        notes.append((rel, title_for(path, body), body))
    return notes


def build_index(root: str | Path, db_path: str | Path) -> int:
    '''Replace the index at db_path with notes collected from root.'''
    notes = collect_notes(root)
    db_file = Path(db_path)
    if db_file.parent and not db_file.parent.exists():
        db_file.parent.mkdir(parents=True, exist_ok=True)

    conn = connect(db_file)
    try:
        init_db(conn)
        reset_index(conn)
        with conn:
            for rel_path, title, body in notes:
                cursor = conn.execute(
                    'INSERT INTO documents(path, title, body) VALUES (?, ?, ?)',
                    (rel_path, title, body),
                )
                doc_id = int(cursor.lastrowid)
                counts = Counter(tokenize(f'{title} {body}'))
                conn.executemany(
                    'INSERT INTO postings(term, doc_id, freq) VALUES (?, ?, ?)',
                    [(term, doc_id, freq) for term, freq in counts.items()],
                )
    finally:
        conn.close()
    return len(notes)


def make_snippet(body: str, terms: Sequence[str], width: int = 120) -> str:
    compact = re.sub(r'\s+', ' ', body).strip()
    if not compact:
        return ''
    lowered = compact.lower()
    for term in terms:
        pos = lowered.find(term)
        if pos >= 0:
            start = max(0, pos - 35)
            end = min(len(compact), pos + width - 35)
            prefix = '...' if start else ''
            suffix = '...' if end < len(compact) else ''
            return f'{prefix}{compact[start:end].strip()}{suffix}'
    return compact[:width].strip() + ('...' if len(compact) > width else '')


def query_index(db_path: str | Path, text: str, top_k: int = 5) -> list[dict[str, object]]:
    '''Rank documents for text using term frequency and inverse document frequency.'''
    if top_k < 1:
        raise ValueError('top_k must be at least 1')
    terms = list(dict.fromkeys(tokenize(text)))
    if not terms:
        return []

    db_file = Path(db_path)
    if not db_file.exists():
        raise FileNotFoundError(f'index not found: {db_file}')

    conn = connect(db_file)
    try:
        init_db(conn)
        doc_count = int(conn.execute('SELECT COUNT(*) FROM documents').fetchone()[0])
        if doc_count == 0:
            return []
        placeholders = ','.join('?' for _ in terms)
        rows = conn.execute(
            f'SELECT term, doc_id, freq FROM postings WHERE term IN ({placeholders})',
            terms,
        ).fetchall()
        if not rows:
            return []

        doc_freq: Counter[str] = Counter()
        for row in rows:
            doc_freq[str(row['term'])] += 1

        scores: Counter[int] = Counter()
        for row in rows:
            term = str(row['term'])
            doc_id = int(row['doc_id'])
            freq = int(row['freq'])
            idf = math.log((doc_count + 1) / (doc_freq[term] + 1)) + 1.0
            scores[doc_id] += (1.0 + math.log(freq)) * idf

        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:top_k]
        ids = [doc_id for doc_id, _ in ranked]
        id_placeholders = ','.join('?' for _ in ids)
        docs = {
            int(row['id']): row
            for row in conn.execute(
                f'SELECT id, path, title, body FROM documents WHERE id IN ({id_placeholders})',
                ids,
            )
        }
        results: list[dict[str, object]] = []
        for doc_id, score in ranked:
            row = docs[doc_id]
            results.append(
                {
                    'path': str(row['path']),
                    'title': str(row['title']),
                    'score': round(float(score), 4),
                    'snippet': make_snippet(str(row['body']), terms),
                }
            )
        return results
    finally:
        conn.close()
