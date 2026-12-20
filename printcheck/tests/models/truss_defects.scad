// Regression model for the joint audit. A base plate with a small strut frame and three planted mistakes:
//  1. a strut that leaves the top node and ends in mid-air (dead end)
//  2. two struts that pass 1.0 mm apart without joining (member gap)
//  3. a diagonal that stops 2 mm short of the node it was aimed at (dead end + near miss)
$fn = 32;
r = 2;
module strut(a, b) { hull() { translate(a) sphere(r); translate(b) sphere(r); } }
cube([80, 30, 4]);
// good frame: two posts and a top beam
strut([10, 15, 2], [10, 15, 50]);
strut([70, 15, 2], [70, 15, 50]);
strut([10, 15, 50], [70, 15, 50]);
// 1. dead end sticking out of the top-left node
strut([10, 15, 50], [22, 15, 62]);
// 2. a post and a slanted strut that miss each other by 1 mm (surface to surface)
strut([40, 15, 2], [40, 15, 30]);
strut([40 + 2*r + 1.0, 5, 10], [40 + 2*r + 1.0, 25, 22]);
// 3. diagonal from the bottom-right that stops short of the top-left node
strut([66, 15, 4], [16, 15, 44]);
