"""Strict provenance schema for published red-team/authentication reconciliation."""

from collections.abc import Mapping
from dataclasses import dataclass

RECONCILIATION_POLICY = (
    "evaluate only published unique keys with exactly one authentication "
    "match; exclude unmatched in the eligible LogOn horizon and ambiguous keys"
)

LABEL_ROW_FIELDS = frozenset({"raw", "unique_keys", "duplicate_rows"})
JOIN_FIELDS = frozenset(
    {
        "matched_unique_keys",
        "unmatched_unique_keys",
        "ambiguous_unique_keys",
        "ambiguous_auth_rows",
        "labelled_auth_rows",
        "policy",
    }
)


def _strict_nonnegative_int(mapping: Mapping[str, object], field: str) -> int:
    value = mapping[field]
    if type(value) is not int or value < 0:
        raise ValueError(f"{field} must be a nonnegative integer")
    return value


@dataclass(frozen=True, slots=True)
class RedTeamReconciliation:
    raw_label_rows: int
    unique_label_keys: int
    duplicate_label_rows: int
    matched_unique_keys: int
    unmatched_unique_keys: int
    ambiguous_unique_keys: int
    ambiguous_auth_rows: int
    labelled_auth_rows: int

    @classmethod
    def from_payloads(
        cls,
        label_rows: object,
        join: object,
        labelled_event_count: object,
    ) -> "RedTeamReconciliation":
        if not isinstance(label_rows, Mapping) or set(label_rows) != LABEL_ROW_FIELDS:
            raise ValueError("redteam_label_rows has an invalid schema")
        if not isinstance(join, Mapping) or set(join) != JOIN_FIELDS:
            raise ValueError("redteam_join has an invalid schema")
        if join["policy"] != RECONCILIATION_POLICY:
            raise ValueError("redteam_join policy is invalid")
        if type(labelled_event_count) is not int or labelled_event_count < 0:
            raise ValueError("labelled_event_count must be a nonnegative integer")

        reconciliation = cls(
            raw_label_rows=_strict_nonnegative_int(label_rows, "raw"),
            unique_label_keys=_strict_nonnegative_int(label_rows, "unique_keys"),
            duplicate_label_rows=_strict_nonnegative_int(
                label_rows, "duplicate_rows"
            ),
            matched_unique_keys=_strict_nonnegative_int(
                join, "matched_unique_keys"
            ),
            unmatched_unique_keys=_strict_nonnegative_int(
                join, "unmatched_unique_keys"
            ),
            ambiguous_unique_keys=_strict_nonnegative_int(
                join, "ambiguous_unique_keys"
            ),
            ambiguous_auth_rows=_strict_nonnegative_int(
                join, "ambiguous_auth_rows"
            ),
            labelled_auth_rows=_strict_nonnegative_int(join, "labelled_auth_rows"),
        )
        reconciliation.validate(labelled_event_count)
        return reconciliation

    def validate(self, labelled_event_count: int) -> None:
        if self.raw_label_rows != (
            self.unique_label_keys + self.duplicate_label_rows
        ):
            raise ValueError("raw/unique/duplicate label counts disagree")
        if self.unique_label_keys != (
            self.matched_unique_keys
            + self.unmatched_unique_keys
            + self.ambiguous_unique_keys
        ):
            raise ValueError("unique-key reconciliation counts disagree")
        if self.labelled_auth_rows != self.matched_unique_keys:
            raise ValueError("matched and labelled authentication counts disagree")
        if self.labelled_auth_rows != labelled_event_count:
            raise ValueError("labelled authentication and event counts disagree")
        if self.ambiguous_unique_keys == 0:
            if self.ambiguous_auth_rows != 0:
                raise ValueError("ambiguous rows require an ambiguous key")
        elif self.ambiguous_auth_rows < 2 * self.ambiguous_unique_keys:
            raise ValueError("each ambiguous key requires at least two auth rows")

    def label_rows_payload(self) -> dict[str, int]:
        return {
            "raw": self.raw_label_rows,
            "unique_keys": self.unique_label_keys,
            "duplicate_rows": self.duplicate_label_rows,
        }

    def join_payload(self) -> dict[str, int | str]:
        return {
            "matched_unique_keys": self.matched_unique_keys,
            "unmatched_unique_keys": self.unmatched_unique_keys,
            "ambiguous_unique_keys": self.ambiguous_unique_keys,
            "ambiguous_auth_rows": self.ambiguous_auth_rows,
            "labelled_auth_rows": self.labelled_auth_rows,
            "policy": RECONCILIATION_POLICY,
        }
