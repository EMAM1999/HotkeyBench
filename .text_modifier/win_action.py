from _winpower import hibernate

actions = {
    "hibernate": hibernate,
}


if len(sys.argv) > 1:
    actions[args[1]](*args[2:])
