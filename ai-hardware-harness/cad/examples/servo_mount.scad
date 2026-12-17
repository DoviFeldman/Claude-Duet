// Parametric servo panel mount (SG90 / MG90S / MG996R footprint) with base flange.
// The servo drops in from the top; tabs rest on the panel; screws self-tap into pilots.
include <../harness.scad>

TYPE  = "sg90";       // "sg90" | "mg90s" | "mg996r"
PANEL_T = 3;
MARGIN = 6;
d = servo_dims(TYPE);
PL = d[3] + 2*MARGIN; PW = d[1] + 2*MARGIN;
BASE_T = 3;
WALL_H = d[8] + BASE_T; // panel top = tab underside; case bottom rests on the base

difference() {
    union() {
        translate([-PL/2, -PW/2, WALL_H - PANEL_T]) cube([PL, PW, PANEL_T]);          // tab panel
        // two side legs down to the base plane
        for (s=[-1,1]) translate([-PL/2, s>0 ? PW/2-3 : -PW/2, 0]) cube([PL, 3, WALL_H]);
        translate([-PL/2, -PW/2-12, 0]) cube([PL, PW+24, BASE_T]);                           // base flange
    }
    translate([0,0,WALL_H]) servo_cut(TYPE, t=PANEL_T);
    for (x=[-PL/2+6, PL/2-6], y=[-PW/2-6, PW/2+6]) translate([x,y,0]) hole(3.4, 3);  // M3 base holes
}
%translate([0,0,BASE_T]) servo_body(TYPE);
echo(str(TYPE, ": shaft axis at x=", servo_shaft_xy(TYPE)[0], " mm, top of spline at z=", BASE_T+d[2]+d[10]));
