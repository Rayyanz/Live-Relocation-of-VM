from .literature import COMMALike, VMBuddiesLike
from .ours import Ours
from .simple import EqualShare, ProportionalObserved
from .static_robust import StaticRobust

# name -> factory; experiments create a fresh policy per run.
POLICIES = {
    "equal": EqualShare,
    "proportional": ProportionalObserved,
    "static_robust": StaticRobust,
    "vmbuddies_like": VMBuddiesLike,
    "comma_like": COMMALike,
    "ours": Ours,
}
