// Regression model for the "doesn't fit together" checks. Two planted mistakes:
//  1. a 10 mm rod meant to end at the upright plate pokes 3 mm out of its back face
//  2. a diagonal brace modelled 3 mm away from the bracket, so it never joins it
cube([60, 40, 5]);                                  // base
translate([0, 0, 0]) cube([5, 40, 60]);             // upright plate (back face at x=0)
translate([-3, 20, 40]) rotate([0, 90, 0]) cylinder(d = 10, h = 40, $fn = 48); // rod: x=-3..37 -> pokes out 3 mm behind
// brace: a slab floating 3 mm off both the base and the upright
translate([8, 5, 8]) rotate([0, -45, 0]) translate([0, 0, -2]) cube([45, 4, 4]);
