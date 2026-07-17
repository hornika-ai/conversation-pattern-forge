"""Normalization from Parser V1.4 source records to source-neutral CPF corpus objects."""

from __future__ import annotations

from copy import deepcopy

from conversation_pattern_forge.adapters.parser_pack_v14 import (
    PACK_SCHEMA,
    ParserPackV14Raw,
)
from conversation_pattern_forge.corpus.identity import SourceIdentity
from conversation_pattern_forge.corpus.models import (
    CorpusAssetObservation,
    CorpusConversation,
    CorpusMessage,
    CorpusPack,
)
from conversation_pattern_forge.serialization import canonical_hash


NORMALIZER_VERSION = "parser-pack-v14-normalizer/1.2.0"


def _derived_id(prefix: str, value: object) -> str:
    suffix = canonical_hash(value).removeprefix("sha256:")[:20]
    return f"{prefix}-{suffix}"


def _opaque_mapping_node_reference(
    source_conversation_id: str,
    source_node_id: str,
) -> str:
    return _derived_id(
        "corpus-mapping-node-ref",
        {
            "source_conversation_id": source_conversation_id,
            "source_node_id": source_node_id,
            "identity_kind": "mapping_node_reference",
            "schema": PACK_SCHEMA,
        },
    )


class ParserPackV14Normalizer:
    """Project raw source identities into deterministic, non-pseudonymous corpus IDs."""

    version = NORMALIZER_VERSION

    def normalize(self, raw: ParserPackV14Raw, *, source_class: str) -> CorpusPack:
        if not source_class:
            raise ValueError("normalization requires an explicit source class")

        conversation_id_map = {
            item.conversation_id: _derived_id(
                "corpus-conversation",
                {"source_conversation_id": item.conversation_id, "schema": PACK_SCHEMA},
            )
            for item in raw.conversations
        }
        message_id_map = {
            (item.conversation_id, item.node_id): _derived_id(
                "corpus-message",
                {
                    "source_conversation_id": item.conversation_id,
                    "source_message_identity": item.message_id or item.node_id,
                    "identity_kind": "message_id" if item.message_id is not None else "node_id",
                    "schema": PACK_SCHEMA,
                },
            )
            for item in raw.messages
        }
        source_message_lookup = {
            (item.conversation_id, item.message_id): message_id_map[
                (item.conversation_id, item.node_id)
            ]
            for item in raw.messages
            if item.message_id is not None
        }

        def normalize_branch_reference(
            source_conversation_id: str,
            source_node_id: str,
        ) -> str:
            scoped_node = (source_conversation_id, source_node_id)
            if scoped_node in message_id_map:
                return message_id_map[scoped_node]
            return _opaque_mapping_node_reference(
                source_conversation_id,
                source_node_id,
            )

        messages_by_conversation: dict[str, list[CorpusMessage]] = {
            item.conversation_id: [] for item in raw.conversations
        }
        for source_conversation_id in messages_by_conversation:
            ordered = sorted(
                (
                    item
                    for item in raw.messages
                    if item.conversation_id == source_conversation_id
                ),
                key=lambda item: item.node_id,
            )
            for position, item in enumerate(ordered):
                corpus_conversation_id = conversation_id_map[source_conversation_id]
                messages_by_conversation[source_conversation_id].append(
                    CorpusMessage(
                        message_id=message_id_map[(source_conversation_id, item.node_id)],
                        conversation_id=corpus_conversation_id,
                        role=item.author_role,
                        content=item.text,
                        position=position,
                        created_at=item.create_time,
                        updated_at=item.update_time,
                        node_id=item.node_id,
                        parent_id=(
                            normalize_branch_reference(
                                source_conversation_id,
                                item.parent_id,
                            )
                            if item.parent_id is not None
                            else None
                        ),
                        child_ids=tuple(
                            normalize_branch_reference(
                                source_conversation_id,
                                child_id,
                            )
                            for child_id in item.child_ids
                        ),
                        content_type=item.content_type,
                        non_text_parts=deepcopy(item.non_text_parts),
                        raw_metadata=deepcopy(item.raw_metadata),
                        source_identity=SourceIdentity(
                            conversation_id=source_conversation_id,
                            message_id=item.message_id,
                            node_id=item.node_id,
                        ),
                    )
                )

        assets_by_conversation: dict[str, list[CorpusAssetObservation]] = {
            item.conversation_id: [] for item in raw.conversations
        }
        for item in sorted(raw.asset_links, key=lambda asset: asset.asset_ref_id):
            corpus_conversation_id = conversation_id_map[item.conversation_id]
            corpus_message_id = (
                source_message_lookup[(item.conversation_id, item.message_id)]
                if item.message_id is not None
                else None
            )
            source_reference = {
                "asset_ref_id": item.asset_ref_id,
                "proof_path": item.proof_path,
                "raw_reference": deepcopy(item.raw_reference),
                "source_origin_fields": deepcopy(item.source_origin_fields),
            }
            assets_by_conversation[item.conversation_id].append(
                CorpusAssetObservation(
                    observation_id=_derived_id(
                        "corpus-asset-observation",
                        {"asset_ref_id": item.asset_ref_id, "schema": PACK_SCHEMA},
                    ),
                    conversation_id=corpus_conversation_id,
                    message_id=corpus_message_id,
                    asset_status=item.asset_status,
                    file_role=item.file_role,
                    provenance_status=item.provenance_status,
                    origin_classification=item.origin_classification,
                    origin_confidence=item.origin_confidence,
                    source_reference=source_reference,
                )
            )

        ordered_conversations = sorted(
            raw.conversations,
            key=lambda item: (item.created_at or "", item.conversation_id),
        )
        conversations = tuple(
            CorpusConversation(
                conversation_id=conversation_id_map[item.conversation_id],
                position=position,
                source_class=source_class,
                messages=tuple(messages_by_conversation[item.conversation_id]),
                created_at=item.created_at,
                updated_at=item.updated_at,
                declared_message_count=item.message_count,
                has_warnings=item.has_warnings,
                asset_observations=tuple(assets_by_conversation[item.conversation_id]),
                source_identity=SourceIdentity(conversation_id=item.conversation_id),
            )
            for position, item in enumerate(ordered_conversations)
        )
        return CorpusPack(
            pack_id=_derived_id(
                "corpus-pack",
                {"source_hash": raw.source_hash, "normalizer_version": self.version},
            ),
            pack_schema=PACK_SCHEMA,
            contract_version=PACK_SCHEMA,
            source_class=source_class,
            conversations=conversations,
            source_hash=raw.source_hash,
        )
