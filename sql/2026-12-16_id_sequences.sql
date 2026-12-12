-- Id sequences (2026-12-16): document audit logs, SDS records, permit documents and document comments were created
-- with an id made from the clock (time x 1,000,000), which does not fit an INTEGER column, so every insert failed.
-- The code now lets the database assign the id; make sure each table has a sequence default.
CREATE SEQUENCE IF NOT EXISTS document_audit_logs_id_seq;
ALTER SEQUENCE document_audit_logs_id_seq OWNED BY document_audit_logs.id;
ALTER TABLE document_audit_logs ALTER COLUMN id SET DEFAULT nextval('document_audit_logs_id_seq');
SELECT setval('document_audit_logs_id_seq', (SELECT COALESCE(MAX(id), 0) + 1 FROM document_audit_logs), false);

CREATE SEQUENCE IF NOT EXISTS sds_documents_id_seq;
ALTER SEQUENCE sds_documents_id_seq OWNED BY sds_documents.id;
ALTER TABLE sds_documents ALTER COLUMN id SET DEFAULT nextval('sds_documents_id_seq');
SELECT setval('sds_documents_id_seq', (SELECT COALESCE(MAX(id), 0) + 1 FROM sds_documents), false);

CREATE SEQUENCE IF NOT EXISTS ptw_documents_id_seq;
ALTER SEQUENCE ptw_documents_id_seq OWNED BY ptw_documents.id;
ALTER TABLE ptw_documents ALTER COLUMN id SET DEFAULT nextval('ptw_documents_id_seq');
SELECT setval('ptw_documents_id_seq', (SELECT COALESCE(MAX(id), 0) + 1 FROM ptw_documents), false);

CREATE SEQUENCE IF NOT EXISTS document_comments_id_seq;
ALTER SEQUENCE document_comments_id_seq OWNED BY document_comments.id;
ALTER TABLE document_comments ALTER COLUMN id SET DEFAULT nextval('document_comments_id_seq');
SELECT setval('document_comments_id_seq', (SELECT COALESCE(MAX(id), 0) + 1 FROM document_comments), false);
