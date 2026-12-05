"""Discover and evaluate declarative CSP meta policies without loading the page."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import subprocess
import tarfile
import tempfile
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from scripts.code_analysis.capabilities import IGNORED
from scripts.code_analysis.network_access import open_url

CSP_EVALUATOR_VERSION = '1.1.8'
CSP_EVALUATOR_INTEGRITY = 'EwOnfYuNbTytvbMKsLixTrRgnjOa0WZCxGy8A9nnSYAicrdwn+T/epU/yjgymmOxlgKnvH+8wXt+7p/8ak5Feg=='
CSP_EVALUATOR_URL = f'https://registry.npmjs.org/csp_evaluator/-/csp_evaluator-{CSP_EVALUATOR_VERSION}.tgz'
MAX_ARCHIVE_BYTES = 500_000
MAX_DOCUMENT_BYTES = 1_000_000
MAX_DOCUMENTS = 256
MAX_POLICIES = 128
MAX_POLICY_LENGTH = 16_384
MAX_REPORT_BYTES = 1_000_000
EVALUATE = """
const { readFileSync } = require('node:fs');
const { CspEvaluator } = require('./dist/evaluator.js');
const { CspParser } = require('./dist/parser.js');
const { Type } = require('./dist/finding.js');
const { Directive } = require('./dist/csp.js');
const knownDirectives = new Set(Object.values(Directive));
const policies = JSON.parse(readFileSync(0, 'utf8'));
const output = policies.map(policy => {
    const csp = new CspParser(policy).csp;
    return new CspEvaluator(csp).evaluate().map(({ type, severity, directive }) => ({
        type, severity, name: Type[type], directive: knownDirectives.has(directive) ? directive : ''
    }));
});
process.stdout.write(JSON.stringify(output));
"""


class Policy(NamedTuple):
    file: str
    line: int
    content: str


class CspMetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.policies: list[tuple[int, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != 'meta':
            return
        attributes = {key: value or '' for key, value in reversed(attrs)}
        if attributes.get('http-equiv', '').lower().strip() == 'content-security-policy':
            value = attributes.get('content', '').strip()
            if value:
                if len(value) > MAX_POLICY_LENGTH or len(self.policies) >= MAX_POLICIES:
                    raise ValueError('CSP Evaluator exceeded its policy size or count limit.')
                self.policies.append((self.getpos()[0], value))


def discover_policies(source: Path) -> list[Policy]:
    source = source.resolve()
    documents = sorted(path for path in source.rglob('*')
                       if path.suffix.lower() in {'.html', '.htm'}
                       and IGNORED.isdisjoint(path.relative_to(source).parts)
                       and not path.is_symlink() and path.is_file()
                       and path.resolve().is_relative_to(source))
    if len(documents) > MAX_DOCUMENTS:
        raise ValueError('CSP Evaluator exceeded its HTML input count limit.')
    policies = []
    for path in documents:
        if path.stat().st_size > MAX_DOCUMENT_BYTES:
            raise ValueError('CSP Evaluator exceeded its HTML file size limit.')
        parser = CspMetaParser()
        parser.feed(path.read_text(encoding='utf-8', errors='replace'))
        parser.close()
        if len(policies) + len(parser.policies) > MAX_POLICIES:
            raise ValueError('CSP Evaluator exceeded its policy count limit.')
        relative = path.relative_to(source).as_posix()
        policies.extend(Policy(relative, line, content) for line, content in parser.policies)
    return policies


def unpack_evaluator(directory: Path) -> None:
    with open_url(CSP_EVALUATOR_URL, timeout=30, allowed_hosts={'registry.npmjs.org'}) as response:
        archive = response.read(MAX_ARCHIVE_BYTES + 1)
    if (len(archive) > MAX_ARCHIVE_BYTES or
            base64.b64encode(hashlib.sha512(archive).digest()).decode('ascii') != CSP_EVALUATOR_INTEGRITY):
        raise ValueError('Pinned CSP Evaluator distribution failed integrity validation.')
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:gz') as distribution:
        for member in distribution:
            parts = PurePosixPath(member.name).parts
            if (member.isfile() and len(parts) >= 3 and parts[:2] == ('package', 'dist')
                    and member.name.endswith('.js')
                    and all(re.fullmatch(r'[A-Za-z0-9_.-]+', part) and part not in {'.', '..'}
                            for part in parts)):
                file = directory.joinpath(*parts[1:])
                file.parent.mkdir(parents=True, exist_ok=True)
                content = distribution.extractfile(member)
                if content is not None:
                    with content:
                        file.write_bytes(content.read())


def evaluate_policies(node: str, policies: list[Policy]) -> list[list[dict]]:
    with tempfile.TemporaryDirectory(prefix='analysis-csp-evaluator-') as scratch:
        work = Path(scratch)
        unpack_evaluator(work)
        result = subprocess.run([node, '-e', EVALUATE], cwd=work,
                                input=json.dumps([item.content for item in policies]),
                                encoding='utf-8', capture_output=True, timeout=30, check=True)
    if len(result.stdout) > MAX_REPORT_BYTES:
        raise ValueError('CSP Evaluator exceeded its diagnostic size limit.')
    diagnostics = json.loads(result.stdout)
    if not isinstance(diagnostics, list) or len(diagnostics) != len(policies):
        raise ValueError('CSP Evaluator did not report a result for every policy.')
    return diagnostics
