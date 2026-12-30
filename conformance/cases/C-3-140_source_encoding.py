#!/usr/bin/env python3
# coding: latin-1
# clause: C-3-140
# spec: section 3 (source encoding, D-12 reads the source at its build path)
# status: P1
# source: Language Reference, Lexical analysis, Encoding declarations
import io
import tokenize


def points(text: str) -> list[int]:
    return [ord(c) for c in text]


café: str = "été"  # déjà vu
print("str", points(café))
print("bytes", list(b"\xe9t\xe9"))
print("f-string", points(f"à {café=}"))
with tokenize.open(__file__) as source:
    text = source.read()
    print("file", source.encoding, points(next(line for line in text.splitlines() if line.startswith("caf"))))

bom: bytes = b"\xef\xbb\xbf" + "nom = 'été'\n".encode()
print("bom", tokenize.detect_encoding(io.BytesIO(bom).readline)[0])
for token in tokenize.tokenize(io.BytesIO(bom).readline):
    if token.type == tokenize.STRING:
        print("literal", points(token.string))
