"""References: a person's library of papers, as archive keeps it and prose reads it.

A library is a folder that is also a git repository: one small JSON file per reference, the
folders and labels, annotations, and attached files by their SHA-256 (the format is in format.py).
Shared by archive (which writes it) and prose (which cites from it,
with archive closed or open).

    format     reading, writing and checking the files
    store      a library on disk: add, change, trash, folders, labels, files, checkpoints, undo
    keys       citation keys (FamilyYear-xx) and the keys a reference was cited by before
    index      the SQLite index beside a library: the list, search, (full text: filled by the PDF reader)
    merge      three-way merge of a reference (and of folders, labels and annotations) by field;
               a note's body by line
    upgrade    a format-1 library brought to format 2 (deterministic, backed up, one checkpoint)
    exchange   BibTeX, RIS and CSL JSON in and out
    duplicates the same paper twice
    documents  references inside documents (prose's references.json): what they carry, merged by paper
    locate     where this person's libraries are (archive's libraries.json)
    ids        what a typed or pasted identifier is (DOI, PMID, PMCID, arXiv, ISBN, address, title)
    lookup     a paper's details from Crossref, DataCite, PubMed / Europe PMC, arXiv, bioRxiv, Open Library
    openaccess a paper's open-access PDF, by lawful routes only (never a shadow library)
    pmc        PubMed Central's open-access PDFs, from NCBI's dataset for programs (pmc-oa-opendata)
    health     retracted, a preprint since published, details missing, a DOI to be found
    verify     the citation audit: each detail checked by rules and against the DOI's registry
               record, the verified mark (lost when a detail changes), repairs field by field
    preprints  a preprint folded into its published paper (and taken apart again); what a cited
               key resolves to, and what to cite when a preprint is picked (the paper, when known)
    pdfevidence what a paper's own first page prints (from the layout of its text), as evidence
               for the audit: only ever to disagree with a record, never to confirm one
    pageevidence what the publisher's page for a DOI says of the paper (its citation_*, Dublin Core,
               PRISM and JSON-LD tags, each detail only where they agree), as evidence of the same
               kind; fetched only when an app asks (page_answer: robots.txt honoured, paced)
    evidencehold a hold the audit found from a PDF or the publisher's page, carried with the
               reference (its details, exports, document copies, merges) so it holds everywhere
"""
