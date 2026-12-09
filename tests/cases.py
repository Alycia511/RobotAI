"""The test maps, in 5 groups (levels).
Each row: (map, seed, what makes it hard). The seed picks the "day": which doors are closed at random and where
random bicycles are parked. Maps without random_doors / random_bikes are the same on every seed.
Do not edit these rows to make a test pass: fix the fleet."""

LEVELS = {
    1: [  # Rush hour: only the other robots are in the way
        ("tests/level1/01_crossing.txt", 0, "Two robots, and their routes cross."),
        ("tests/level1/02_one_exit.txt", 0, "Three robots, ONE narrow exit from the canteen."),
        ("tests/level1/03_face_to_face.txt", 0, "Each robot's order is right behind the other robot."),
        ("tests/level1/04_lunch_rush.txt", 0, "Four robots leave at once. (The workshop robot gets lucky here.)"),
    ],
    2: [  # Closed doors: re-plan, remember, no endless loops
        ("tests/level2/01_closed_door.txt", 0, "The short way is a closed door: the robot only finds out when it sees it."),
        ("tests/level2/02_three_doors.txt", 0, "Two closed doors in a row. Remember both."),
        ("tests/level2/03_dead_end.txt", 0, "A narrow corridor ends at a closed door. Turn back and do not come back."),
        ("tests/level2/04_two_robots_one_door.txt", 0, "Both orders are behind the same closed door."),
    ],
    3: [  # Surprises: bicycles and cleaning carts that are not on the floor plan
        ("tests/level3/01_bike.txt", 0, "A bicycle blocks the short corridor."),
        ("tests/level3/02_cart_appears.txt", 0, "A cleaning cart is parked on the route AFTER the robot planned it."),
        ("tests/level3/03_cart_leaves.txt", 0, "The only way is blocked until step 20. Do not give up, do not wander off."),
        ("tests/level3/04_bikes_everywhere.txt", 1, "Three robots and random bicycles (day 1)."),
        ("tests/level3/04_bikes_everywhere.txt", 2, "Three robots and random bicycles (day 2)."),
        ("tests/level3/04_bikes_everywhere.txt", 3, "Three robots and random bicycles (day 3)."),
    ],
    4: [  # Narrow corridors: who gives way?
        ("tests/level4/01_head_on.txt", 0, "One narrow corridor, two robots, opposite directions."),
        ("tests/level4/02_back_out.txt", 0, "Both robots are in a dead-end corridor and must both turn back."),
        ("tests/level4/03_round_trip.txt", 0, "Deliver and come back: robots meet in the corridor going both ways."),
        ("tests/level4/04_crossroads.txt", 0, "Four robots, and every route passes the same few cells."),
    ],
    5: [  # The whole campus, on different days
        ("tests/level5/tell_your_friends.txt", 0, "Tight time limit: only a fleet that SHARES what it sees makes it."),
        ("maps/campus.txt", 1, "The example campus, day 1."),
        ("maps/campus.txt", 2, "The example campus, day 2."),
        ("maps/campus.txt", 3, "The example campus, day 3."),
        ("maps/campus_return.txt", 1, "Busy lunch hour with round trips, day 1."),
        ("maps/campus_return.txt", 4, "Busy lunch hour with round trips, day 4."),
        ("maps/campus_return.txt", 6, "Busy lunch hour with round trips, day 6."),
    ],
}
