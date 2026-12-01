// MongoDB 8 Evidence Collection Schema Validation & Compound Indexes
db = db.getSiblingDB("insurance_evidence");

db.createCollection("claim_evidence_bundles", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["claim_id", "policy_id", "attachments", "created_at"],
      properties: {
        claim_id: { bsonType: "string" },
        policy_id: { bsonType: "string" },
        attachments: {
          bsonType: "array",
          items: {
            bsonType: "object",
            required: ["kind", "s3_uri", "sha256"],
            properties: {
              kind: { enum: ["POLICE_REPORT_PDF", "ADJUSTER_PHOTO", "TELEMATICS_PCAP", "HOSPITAL_EDI_837"] },
              s3_uri: { bsonType: "string" },
              sha256: { bsonType: "string" }
            }
          }
        },
        ocr_extracted_text: { bsonType: "string" },
        created_at: { bsonType: "date" }
      }
    }
  }
});

db.claim_evidence_bundles.createIndex({ claim_id: 1 }, { unique: true });
db.claim_evidence_bundles.createIndex({ policy_id: 1, created_at: -1 });
db.claim_evidence_bundles.createIndex({ ocr_extracted_text: "text" });
