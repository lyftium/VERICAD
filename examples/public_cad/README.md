# Public NASA and NIST CAD fixtures

These files are unmodified copies of public U.S. government works. They are
the NASA GSFC drawing-standards sheet used by the existing
`nasa-gsfc-x673-p092` review record, and the NIST CTC-02 STEP AP242 model
named in the VERICAD screenshots.

They are not customer drawings. Redistribution here does not imply NASA or
NIST endorsement. Do not use the NASA insignia or the NIST logo as a product
mark.

## Files

| File | SHA-256 | Bytes | Source |
|---|---|---:|---|
| `NASA_GSFC-X-673-64-1F.pdf` | `a595b14ba2affe1786aa6e8e8b3863bd6c7e7ddffa16d69c1cb092bce64dc8a4` | 738212 | [NASA SSRI KB PDF](https://s3vi.ndc.nasa.gov/ssri-kb/static/resources/NASA%20GSFC-X-673-64-1F.pdf) |
| `nist_ctc_02_asme1_ap242-e2.stp` | `99a0a2079ddeb64d05c2432cbe931fa17c89da60d8b0bcb0b11bd0ed94fa2e68` | 1981342 | Member of [NIST PMI STEP files](https://www.nist.gov/document/nist-pmi-step-files) |
| `NIST-PMI-STEP-Files-README.txt` | `38370e202d8a765331efb6339b759cac0c21d8eaed42487ec982737ca43c7a2e` | 1711 | Same NIST STEP archive `README.txt` |
| `NIST-CTC-Definitions-README.txt` | `58b4db26c673401cb8c72975687f86639a6e630b84c65a51e70e406df64c84f0` | 2447 | [NIST CTC definitions](https://www.nist.gov/document/nist-ctc-test-case-definitions) archive `README.txt` |

NIST STEP archive `NIST-PMI-STEP-Files.zip` SHA-256:
`8fa78429e6d8d9b0d7681d223b6aa9ec98c3772185c55b1a0e3679b21c181911`

NIST CTC definitions archive SHA-256:
`79ebc74d99eb05c0d23de1c1d8730651fa2a24def56f647bac21dd439ec40690`

Landing pages:
[NIST MBE PMI downloads](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-0),
[NIST disclaimer](https://www.nist.gov/disclaimer),
[NASA STI copyright notice](https://sti.nasa.gov/disclaimers/).

## NASA sheet identity

The PDF is GSFC `X-673-64-1F`, *Engineering Drawing Standards Manual*,
August 1994, 128 pages. PDF page 92 is printed page 80 and contains
Figure 34, *Sample Assembly Drawing With List of Material*. That sheet is
the `nasa-gsfc-x673-p092` fixture named by
`examples/nasa_gsfc_active_learning_sample.json`.

The 14 list-of-material part numbers on that page match the sample
`bom_ground_truth` part numbers. The sheet text reads `NUT, 1/4-2B UNF-3B`
for item 14. The sample `document_sha256`
`be9b89feaf63454e5c93e497d4db0897b420f926438751405d3e4f519c5a70d1` does
**not** match this PDF or the page-92 renders checked when the file was
added. The sample hash is left unchanged.

NTRS lists the 1964 GSFC manual as a U.S. government work, public use
permitted. NASA STI states that U.S. government documents may be reproduced
and distributed unless a copyright notice says otherwise. This PDF has no
such notice. NASA identifiers on the sheet stay in their factual context.

## NIST CTC-02

`nist_ctc_02_asme1_ap242-e2.stp` is the CTC-02 AP242 edition 2 file from the
NIST MBE PMI Validation and Conformance Testing project. The CTC definitions
README states that the test system is a U.S. government work, not subject to
copyright under 17 U.S.C. §105, and that the test cases and CAD models can
be used without restriction. NIST asks for acknowledgement and does not
allow use of the NIST logo.

NIST notes that these STEP files are not error-free reference files.

## What this directory does not contain

YOLO / LLaVA weights, MCP tools, and the workbench rule engine are still
unpublished. Adding these fixtures does not by itself create a CAD-loop
score.
