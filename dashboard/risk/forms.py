import math

from django import forms

from .explain import FEATURE_LABELS

INTEGER_FEATURES = {"la", "ld", "nf", "nd", "ns"}  # counts of lines, files, directories, subsystems
SMALLEST_VALUE = {"nf": 1, "nd": 1, "ns": 1}        # a commit changes at least one file


class CommitForm(forms.Form):
    """The 12 change metrics of one commit; every field starts at the training median."""

    def __init__(self, *args, info, **kwargs):
        super().__init__(*args, **kwargs)
        for feature in info["features"]:
            stats = info["feature_stats"][feature]
            is_count = feature in INTEGER_FEATURES
            field_class = forms.IntegerField if is_count else forms.FloatField
            median = stats["median"]
            self.fields[feature] = field_class(
                label=FEATURE_LABELS[feature],
                min_value=SMALLEST_VALUE.get(feature, 0),
                initial=int(round(median)) if is_count else round(median, 2),
                help_text=f"Typical range: {stats['p01']:g} to {stats['p99']:g}",
            )

    def clean(self):
        """Reject combinations that cannot happen (they never occur in the dataset)."""
        data = super().clean()
        files, directories = data.get("nf"), data.get("nd")
        subsystems, entropy = data.get("ns"), data.get("ent")

        if files is not None and directories is not None and directories > files:
            self.add_error("nd", "Directories changed cannot exceed files changed.")
        if files is not None and subsystems is not None and subsystems > files:
            self.add_error("ns", "Subsystems changed cannot exceed files changed.")
        if files is not None and entropy is not None and entropy > math.log2(files) + 1e-6:
            self.add_error("ent", f"Entropy cannot exceed log2(files changed) = {math.log2(files):.2f}.")
        return data
