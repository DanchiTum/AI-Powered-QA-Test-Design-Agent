# Controlled evaluation data

`data/sample/forms.html` is a synthetic, hand-authored static HTML fixture
created for this repository's offline benchmark. It contains checkbox, number,
email, required text, select, and form controls with no credentials, personal
data, tracking identifiers, or third-party content.

The fixture is distributed under the repository's existing project license and
is used only for local parsing, deterministic scenario generation, and
syntax/controlled-browser tests. It does not represent permission to test any
external website, and it is not a crawler corpus. External live evaluations
use only public pages that are authorized for read-only inspection; forms are
not submitted.
