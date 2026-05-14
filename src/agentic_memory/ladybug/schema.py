"""Native LadybugDB schema contract for Agentic Memory parity.

The first Ladybug migration used a universal ``GraphNode`` / ``GraphRel``
compatibility schema so we could load a Neo4j snapshot without deciding the
final storage model up front. That was useful for proving route and MCP parity,
but it hides the domain model from Ladybug.

This module names the long-term logical tables we expect in a native Ladybug
database. The DDL is intentionally explicit because Ladybug is schema-first:
future migration scripts and agents should be able to open this file and see
how Neo4j's labels/relationships map into Ladybug node and relationship tables.
"""

from __future__ import annotations

from dataclasses import dataclass


VECTOR_DIMENSIONS = 3072


@dataclass(frozen=True)
class LadybugTableGroup:
    """One domain slice of the native Agentic Memory Ladybug schema.

    Attributes:
        name: Human-readable group name used in reports.
        ddl: Ordered DDL statements. They are plain Cypher strings so callers
            can execute them with the ``lbug`` CLI or Python bindings.
    """

    name: str
    ddl: tuple[str, ...]


EXPLICIT_MEMORY_SCHEMA = LadybugTableGroup(
    name="explicit_memory",
    ddl=(
        f"""
CREATE NODE TABLE MemoryEntity(
  id STRING PRIMARY KEY,
  repo_id STRING,
  project_id STRING,
  account_id STRING,
  name STRING,
  entity_type STRING,
  observation_text STRING,
  observations_json STRING,
  metadata_json STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  created_at STRING,
  updated_at STRING
);
""".strip(),
        """
CREATE REL TABLE MemoryEntityRelation(
  FROM MemoryEntity TO MemoryEntity,
  rel_id STRING,
  rel_type STRING,
  repo_id STRING,
  project_id STRING,
  account_id STRING,
  properties_json STRING,
  created_at STRING,
  MANY_MANY
);
""".strip(),
    ),
)


CODE_SCHEMA = LadybugTableGroup(
    name="code",
    ddl=(
        """
CREATE NODE TABLE File(
  id STRING PRIMARY KEY,
  repo_id STRING,
  path STRING,
  name STRING,
  text STRING,
  properties_json STRING
);
""".strip(),
        """
CREATE NODE TABLE Function(
  id STRING PRIMARY KEY,
  repo_id STRING,
  path STRING,
  name STRING,
  qualified_name STRING,
  signature STRING,
  docstring STRING,
  text STRING,
  properties_json STRING
);
""".strip(),
        """
CREATE NODE TABLE Class(
  id STRING PRIMARY KEY,
  repo_id STRING,
  path STRING,
  name STRING,
  qualified_name STRING,
  docstring STRING,
  text STRING,
  properties_json STRING
);
""".strip(),
        f"""
CREATE NODE TABLE Chunk(
  id STRING PRIMARY KEY,
  repo_id STRING,
  path STRING,
  name STRING,
  text STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  properties_json STRING
);
""".strip(),
        "CREATE REL TABLE DEFINES(FROM File TO Function, FROM File TO Class, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE IMPORTS(FROM File TO File, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE HAS_METHOD(FROM Class TO Function, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE DESCRIBES(FROM Chunk TO Function, FROM Chunk TO Class, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE CALLS(FROM Function TO Function, properties_json STRING, MANY_MANY);",
    ),
)


TRACE_SCHEMA = LadybugTableGroup(
    name="trace",
    ddl=(
        """
CREATE NODE TABLE CodeTraceRun(
  id STRING PRIMARY KEY,
  repo_id STRING,
  root_signature STRING,
  root_file_ohash STRING,
  trace_id STRING,
  model STRING,
  max_depth INT64,
  status STRING,
  unresolved_json STRING,
  created_at STRING,
  properties_json STRING
);
""".strip(),
        "CREATE REL TABLE TRACES_ROOT(FROM CodeTraceRun TO Function, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE JIT_CALLS_DIRECT(FROM Function TO Function, trace_id STRING, edge_type STRING, confidence STRING, rationale STRING, evidence STRING, model STRING, root_signature STRING, root_file_ohash STRING, properties_json STRING, created_at STRING, MANY_MANY);",
        "CREATE REL TABLE JIT_CALLS_CALLBACK(FROM Function TO Function, trace_id STRING, edge_type STRING, confidence STRING, rationale STRING, evidence STRING, model STRING, root_signature STRING, root_file_ohash STRING, properties_json STRING, created_at STRING, MANY_MANY);",
        "CREATE REL TABLE JIT_MESSAGE_FLOW(FROM Function TO Function, trace_id STRING, edge_type STRING, confidence STRING, rationale STRING, evidence STRING, model STRING, root_signature STRING, root_file_ohash STRING, properties_json STRING, created_at STRING, MANY_MANY);",
    ),
)


PROJECT_SCHEMA = LadybugTableGroup(
    name="project",
    ddl=(
        """
CREATE NODE TABLE Project(
  id STRING PRIMARY KEY,
  repo_id STRING,
  display_name STRING,
  created_at STRING,
  updated_at STRING,
  properties_json STRING
);
""".strip(),
    ),
)


GIT_SCHEMA = LadybugTableGroup(
    name="git",
    ddl=(
        """
CREATE NODE TABLE GitRepo(
  id STRING PRIMARY KEY,
  repo_id STRING,
  root_path STRING,
  remote_url STRING,
  default_branch STRING,
  properties_json STRING
);
""".strip(),
        """
CREATE NODE TABLE GitCommit(
  id STRING PRIMARY KEY,
  repo_id STRING,
  sha STRING,
  committed_at STRING,
  message_subject STRING,
  message_body STRING,
  properties_json STRING
);
""".strip(),
        """
CREATE NODE TABLE GitAuthor(
  id STRING PRIMARY KEY,
  repo_id STRING,
  email_norm STRING,
  name_latest STRING,
  properties_json STRING
);
""".strip(),
        """
CREATE NODE TABLE GitFileVersion(
  id STRING PRIMARY KEY,
  repo_id STRING,
  sha STRING,
  path STRING,
  change_type STRING,
  additions INT64,
  deletions INT64,
  properties_json STRING
);
""".strip(),
        "CREATE REL TABLE HAS_COMMIT(FROM GitRepo TO GitCommit, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE AUTHORED_BY(FROM GitCommit TO GitAuthor, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE TOUCHES(FROM GitCommit TO GitFileVersion, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE VERSION_OF(FROM GitFileVersion TO File, properties_json STRING, MANY_MANY);",
    ),
)


RESEARCH_SCHEMA = LadybugTableGroup(
    name="research",
    ddl=(
        """
CREATE NODE TABLE ResearchReport(
  id STRING PRIMARY KEY,
  project_id STRING,
  account_id STRING,
  title STRING,
  text STRING,
  properties_json STRING
);
""".strip(),
        f"""
CREATE NODE TABLE ResearchChunk(
  id STRING PRIMARY KEY,
  project_id STRING,
  account_id STRING,
  title STRING,
  text STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  properties_json STRING
);
""".strip(),
        f"""
CREATE NODE TABLE ResearchFinding(
  id STRING PRIMARY KEY,
  project_id STRING,
  account_id STRING,
  title STRING,
  text STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  properties_json STRING
);
""".strip(),
        "CREATE REL TABLE HAS_CHUNK(FROM ResearchReport TO ResearchChunk, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE RESEARCH_PART_OF(FROM ResearchChunk TO ResearchReport, properties_json STRING, MANY_MANY);",
    ),
)


CONVERSATION_SCHEMA = LadybugTableGroup(
    name="conversation",
    ddl=(
        """
CREATE NODE TABLE ConversationSession(
  id STRING PRIMARY KEY,
  session_id STRING,
  project_id STRING,
  account_id STRING,
  source_agent STRING,
  text STRING,
  properties_json STRING
);
""".strip(),
        f"""
CREATE NODE TABLE ConversationTurn(
  id STRING PRIMARY KEY,
  session_id STRING,
  turn_index INT64,
  project_id STRING,
  account_id STRING,
  role STRING,
  text STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  properties_json STRING
);
""".strip(),
        "CREATE REL TABLE HAS_TURN(FROM ConversationSession TO ConversationTurn, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE CONVERSATION_PART_OF(FROM ConversationTurn TO ConversationSession, properties_json STRING, MANY_MANY);",
    ),
)


ENTITY_SCHEMA = LadybugTableGroup(
    name="entity",
    ddl=(
        """
CREATE NODE TABLE Entity(
  id STRING PRIMARY KEY,
  name STRING,
  entity_type STRING,
  properties_json STRING
);
""".strip(),
        "CREATE REL TABLE ABOUT(FROM ResearchChunk TO Entity, FROM ResearchFinding TO Entity, FROM ConversationTurn TO Entity, FROM MemoryEntity TO Entity, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE MENTIONS(FROM ResearchChunk TO Entity, FROM ResearchFinding TO Entity, FROM ConversationTurn TO Entity, FROM MemoryEntity TO Entity, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE CITES(FROM ResearchFinding TO Entity, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE EntityRelation(FROM Entity TO Entity, rel_type STRING, properties_json STRING, MANY_MANY);",
    ),
)


HEALTHCARE_SCHEMA = LadybugTableGroup(
    name="healthcare",
    ddl=(
        f"""
CREATE NODE TABLE HealthcareEncounter(
  id STRING PRIMARY KEY,
  project_id STRING,
  patient_id STRING,
  encounter_id STRING,
  provider_id STRING,
  start_time STRING,
  stop_time STRING,
  encounter_class STRING,
  code STRING,
  description STRING,
  text STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  embedding_model STRING,
  properties_json STRING
);
""".strip(),
        f"""
CREATE NODE TABLE HealthcareCondition(
  id STRING PRIMARY KEY,
  project_id STRING,
  patient_id STRING,
  encounter_id STRING,
  code STRING,
  description STRING,
  start_time STRING,
  stop_time STRING,
  text STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  embedding_model STRING,
  properties_json STRING
);
""".strip(),
        f"""
CREATE NODE TABLE HealthcareMedication(
  id STRING PRIMARY KEY,
  project_id STRING,
  patient_id STRING,
  encounter_id STRING,
  code STRING,
  description STRING,
  start_time STRING,
  stop_time STRING,
  text STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  embedding_model STRING,
  properties_json STRING
);
""".strip(),
        f"""
CREATE NODE TABLE HealthcareObservation(
  id STRING PRIMARY KEY,
  project_id STRING,
  patient_id STRING,
  encounter_id STRING,
  code STRING,
  description STRING,
  value STRING,
  unit STRING,
  observed_at STRING,
  text STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  embedding_model STRING,
  properties_json STRING
);
""".strip(),
        f"""
CREATE NODE TABLE HealthcareProcedure(
  id STRING PRIMARY KEY,
  project_id STRING,
  patient_id STRING,
  encounter_id STRING,
  code STRING,
  description STRING,
  start_time STRING,
  stop_time STRING,
  text STRING,
  embedding FLOAT[{VECTOR_DIMENSIONS}],
  embedding_model STRING,
  properties_json STRING
);
""".strip(),
        "CREATE REL TABLE HAD_ENCOUNTER(FROM Entity TO HealthcareEncounter, effective_start STRING, confidence DOUBLE, support_count INT64, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE TREATED_BY(FROM HealthcareEncounter TO Entity, effective_start STRING, confidence DOUBLE, support_count INT64, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE DIAGNOSED_WITH(FROM Entity TO HealthcareCondition, effective_start STRING, effective_stop STRING, confidence DOUBLE, support_count INT64, contradiction_count INT64, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE PRESCRIBED(FROM Entity TO HealthcareMedication, effective_start STRING, effective_stop STRING, confidence DOUBLE, support_count INT64, contradiction_count INT64, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE HEALTHCARE_CONDITION_MENTIONS(FROM HealthcareCondition TO Entity, effective_start STRING, effective_stop STRING, confidence DOUBLE, support_count INT64, contradiction_count INT64, properties_json STRING, MANY_MANY);",
        "CREATE REL TABLE HEALTHCARE_MEDICATION_MENTIONS(FROM HealthcareMedication TO Entity, effective_start STRING, effective_stop STRING, confidence DOUBLE, support_count INT64, contradiction_count INT64, properties_json STRING, MANY_MANY);",
    ),
)


NATIVE_SCHEMA_GROUPS: tuple[LadybugTableGroup, ...] = (
    PROJECT_SCHEMA,
    EXPLICIT_MEMORY_SCHEMA,
    CODE_SCHEMA,
    TRACE_SCHEMA,
    GIT_SCHEMA,
    RESEARCH_SCHEMA,
    CONVERSATION_SCHEMA,
    ENTITY_SCHEMA,
    HEALTHCARE_SCHEMA,
)


def native_schema_ddl() -> list[str]:
    """Return ordered DDL statements for the native Ladybug schema."""

    statements: list[str] = []
    for group in NATIVE_SCHEMA_GROUPS:
        statements.extend(group.ddl)
    return statements
