SAMPLES = {
    "reporting": {"title":"Reporting tool", "requirements":[
        {"ref":"URS-001","title":"Restrict protocol approval","acceptance":"Only a QA Reviewer can record an approval. The draft author cannot approve their own draft."},
        {"ref":"URS-002","title":"Record approval history","acceptance":"A successful approval records the reviewer identity, UTC time, draft ID and reviewed digest."},
        {"ref":"URS-003","title":"Filter audit history by date","acceptance":"Events outside the selected inclusive UTC time range are excluded."},
    ]},
    "lims":{"title":"Laboratory information management system","requirements":[
        {"ref":"URS-001","title":"Require unique sample accession IDs","acceptance":"A duplicate sample accession ID is rejected and the original sample remains available."},
        {"ref":"URS-002","title":"Require justification when correcting a result","acceptance":"A correction without a reason is rejected. Accepted corrections preserve the previous result."},
        {"ref":"URS-003","title":"Link reported results to sample records","acceptance":"Each released result references the originating sample and the reviewer."},
    ]},
    "documents":{"title":"Controlled document management","requirements":[
        {"ref":"URS-001","title":"Restrict release to quality reviewers","acceptance":"An Author cannot release a controlled procedure."},
        {"ref":"URS-002","title":"Retain superseded versions","acceptance":"Publishing a revision preserves the prior version and its approval record."},
        {"ref":"URS-003","title":"Record training acknowledgment","acceptance":"An acknowledgment references the employee and the exact document revision."},
    ]},
}
