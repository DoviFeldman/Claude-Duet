// Tolerance coupon — print FIRST on every new printer/filament.
// Then set HOLE_COMP / TOL in your designs from what fits:
//  Row A: M3 clearance holes  (find smallest a M3 screw passes freely)   → clearance d
//  Row B: M3 heat-insert holes (insert goes in straight, holds)          → insert_hole d
//  Row C: 608 bearing pockets  (press by hand / vise)                    → bearing fit
//  Row D: peg slots: 5 mm pegs into slots with gap 0.10..0.40 per side   → TOL
//  Row E: M3 nut traps AF 5.6..6.0                                        → nut AF
include <../harness.scad>
$fn = 64;

W = 125; D = 86; T = 6;
module label(s, x, y) { translate([x, y, T-0.6]) linear_extrude(1) text(s, size=3, halign="center"); }

difference() {
    cube([W, D, T]);
    // A: clearance holes 3.1..3.7
    for (i=[0:6]) { d = 3.1 + i*0.1; translate([10+i*12, 76, 0]) translate([0,0,-1]) cylinder(d=d, h=T+2); }
    // B: insert holes 3.8..4.4
    for (i=[0:6]) { d = 3.8 + i*0.1; translate([10+i*12, 62, T-6.7]) cylinder(d=d, h=7); }
    // C: 608 pockets OD 22.0, 22.1, 22.2, 22.3 (depth 5 of 7: easy to push out)
    for (i=[0:3]) translate([15+i*28, 38, T-5]) cylinder(d=22.0+i*0.1, h=6, $fn=128);
    // E: nut traps (row at y=12)
    for (i=[0:4]) translate([10+i*12, 12, T-2.7]) cylinder(d=(5.6+i*0.1)/cos(30), h=3, $fn=6);
    // D: slots for 5 mm square pegs, gap per side 0.1..0.4
    for (i=[0:3]) { g = 0.1 + i*0.1; translate([72+i*13 - (5+2*g)/2, 12-(5+2*g)/2, 1]) cube([5+2*g, 5+2*g, T]); }
}
// engraved labels sit on top surface
for (i=[0:6]) translate([10+i*12, 70, T]) linear_extrude(0.6) text(str(3.1+i*0.1), size=2.4, halign="center");
for (i=[0:6]) translate([10+i*12, 56, T]) linear_extrude(0.6) text(str(3.8+i*0.1), size=2.4, halign="center");
for (i=[0:3]) translate([15+i*28, 24, T]) linear_extrude(0.6) text(str(22.0+i*0.1), size=2.6, halign="center");
for (i=[0:4]) translate([10+i*12, 3, T]) linear_extrude(0.6) text(str(5.6+i*0.1), size=2.2, halign="center");
for (i=[0:3]) translate([72+i*13, 3, T]) linear_extrude(0.6) text(str(0.1+i*0.1), size=2.4, halign="center");
// pegs (print with the coupon, snap off)
for (i=[0:3]) translate([72+i*13 - 2.5, -12, 0]) cube([5, 5, 8]);   // loose pegs, off the coupon
