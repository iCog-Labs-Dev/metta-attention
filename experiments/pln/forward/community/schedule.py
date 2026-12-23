import random


def group_schedule(statements, people, person_order, shuffle_seed):
    neighbors = {person: set() for person in people}
    for _, (term, tv), _ in statements:
        if len(term) != 3 or term[0] != "Inheritance" or term[2] != "friend" or tv[1] <= 0:
            continue
        pair = term[1]
        if not isinstance(pair, list) or len(pair) != 3 or pair[0] != "Product":
            continue
        left, right = pair[1:]
        if left in people and right in people:
            neighbors[left].add(right)
            neighbors[right].add(left)

    components = []
    visited = set()
    for person in people:
        if person in visited:
            continue
        component = {person}
        pending = [person]
        while pending:
            adjacent = neighbors[pending.pop()] - component
            component.update(adjacent)
            pending.extend(adjacent)
        visited.update(component)
        components.append([p for p in people if p in component])

    groups = components
    if shuffle_seed is not None:
        pool = list(people)
        random.Random(shuffle_seed).shuffle(pool)
        groups = []
        for component in components:
            group = pool[:len(component)]
            del pool[:len(component)]
            groups.append([p for p in people if p in group])
    slots = sorted(range(len(components)), key=lambda i: min(person_order.index(p) for p in components[i]))
    return [groups[i] for i in slots]
