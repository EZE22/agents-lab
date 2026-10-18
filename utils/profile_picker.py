"""Interactive picker for a Foundry profile and, when it has several, one of its keys."""
from foundry_client.config import DEFAULT_PROFILE, load_profiles
from foundry_client.masking import mask_key

CANCEL = "q"
DIM = "\033[2m"
RESET = "\033[0m"


def _ask(prompt, input_fn):
    """Return the stripped answer, treating end of input or Ctrl-C as cancel."""
    try:
        return input_fn(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        return CANCEL


def _key_summary(profile):
    """Describe the keys without ever showing a full one."""
    if len(profile.keys) > 1:
        return f"{len(profile.keys)} keys"
    if profile.keys:
        return mask_key(profile.keys[0][1])
    return "no key"


def _row(number, profile, is_default, color):
    marker = " (default)" if is_default else ""
    line = (
        f"{number}) {profile.name}{marker}  [{profile.api}]  "
        f"{profile.deployment or '-'}  {_key_summary(profile)}"
    )
    if profile.problem:
        line += f"  unavailable: {profile.problem}"
        if color:
            line = f"{DIM}{line}{RESET}"
    return line


def _pick_key(profile, input_fn, print_fn):
    """Return the chosen key index, or None if the user cancels."""
    print_fn(f"Keys for {profile.name}:")
    for number, (var_name, value) in enumerate(profile.keys, 1):
        print_fn(f"{number}) {var_name}  {mask_key(value)}")
    while True:
        answer = _ask("Key number (Enter for 1, q to cancel): ", input_fn)
        if answer.lower() == CANCEL:
            return None
        if answer == "":
            return 0
        if answer.isdecimal() and 1 <= int(answer) <= len(profile.keys):
            return int(answer) - 1
        print_fn(f"Enter a number from 1 to {len(profile.keys)}, or q to cancel.")


def choose_profile(profiles, default_name=DEFAULT_PROFILE, input_fn=input, print_fn=print, color=False):
    """Return (profile, key_index) for the user's choice, or None if they cancel.

    A profile with a problem is listed greyed out and cannot be selected. Only
    masked keys are ever passed to print_fn or input_fn.
    """
    names = list(profiles)
    default = profiles.get(default_name)
    default_ok = default is not None and not default.problem

    print_fn("Profiles:")
    for number, name in enumerate(names, 1):
        print_fn(_row(number, profiles[name], name == default_name, color))
    if not any(not profile.problem for profile in profiles.values()):
        print_fn("No usable profiles found.")
        return None

    prompt = "Profile number (Enter for default, q to cancel): " if default_ok else "Profile number (q to cancel): "
    while True:
        answer = _ask(prompt, input_fn)
        if answer.lower() == CANCEL:
            return None
        if answer == "":
            if default_ok:
                profile = default
                break
            print_fn("There is no usable default; pick a number.")
            continue
        if not answer.isdecimal() or not 1 <= int(answer) <= len(names):
            print_fn(f"Enter a number from 1 to {len(names)}, or q to cancel.")
            continue
        chosen = profiles[names[int(answer) - 1]]
        if chosen.problem:
            print_fn(f"{chosen.name} cannot be selected: {chosen.problem}.")
            continue
        profile = chosen
        break

    if len(profile.keys) == 1:
        return profile, 0
    key_index = _pick_key(profile, input_fn, print_fn)
    return None if key_index is None else (profile, key_index)


if __name__ == "__main__":
    import sys

    result = choose_profile(load_profiles(), color=sys.stdout.isatty())
    if result is None:
        print("Cancelled.")
    else:
        picked, index = result
        var_name, value = picked.keys[index]
        print(f"Selected profile '{picked.name}', key {var_name} ({mask_key(value)})")
