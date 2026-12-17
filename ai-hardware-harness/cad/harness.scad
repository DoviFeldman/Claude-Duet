// =====================================================================
// AI Hardware Harness — OpenSCAD part library
// Usage:  include <harness.scad>   (path relative to your file)
//         (include, not use: `use` does not import the dimension constants)
// Dims mirror data/components.json. Values marked VERIFY vary by vendor:
// they are module parameters so you can override after measuring.
//
// Conventions
//  * Units mm. Bodies (*_body) are for visual fit checks: render them in
//    a %-modifier or a separate colour, never union them into the print.
//  * Cut-outs (*_cut, *_holes) are meant to be difference()'d from your part.
//    They already include printing clearance via `tol` / HOLE_COMP.
//  * Mounting face sits on z=0 unless stated; holes extend from z=-1 to z=h.
// =====================================================================

HOLE_COMP = 0.2;   // added to vertical hole diameters (printer-dependent)
TOL       = 0.15;  // default snug clearance per side
$fn = 48;

// ---------------- Basic helpers ----------------
module hole(d, h=10, comp=HOLE_COMP) {           // vertical clearance hole
    translate([0,0,-1]) cylinder(d=d+comp, h=h+2, $fn=max(32, ceil(d*12)));
}
module teardrop(d, h=10, comp=HOLE_COMP) {       // horizontal hole along Y, no support
    r = (d+comp)/2;
    rotate([90,0,0]) translate([0,0,-h/2]) linear_extrude(h)
        union() { circle(r=r, $fn=48); rotate(45) square(r); }
}
module rounded_box(size, r=2) {
    hull() for (x=[r, size[0]-r], y=[r, size[1]-r])
        translate([x,y,0]) cylinder(r=r, h=size[2]);
}
module nut_trap(af=5.5, h=2.4, extra=0.3) {      // hex pocket, z from 0 to h+extra
    cylinder(d=(af+extra)/cos(30), h=h+extra, $fn=6);
}
module nut_slot(af=5.5, h=2.4, len=10, extra=0.3) { // side-entry slot along +X
    nut_trap(af, h, extra);
    translate([0,-(af+extra)/2,0]) cube([len, af+extra, h+extra]);
}
module insert_hole(d=4.0, depth=6.7) { translate([0,0,-depth]) cylinder(d=d, h=depth+0.01); }
module counterbore(d_hole=3.4, d_head=6.1, head_h=3.3, h=10) {
    hole(d_hole, h);
    translate([0,0,h-head_h]) cylinder(d=d_head, h=head_h+1);
}
module standoff(h=5, od=6, id=2.7) { difference() { cylinder(d=od, h=h); translate([0,0,0.6]) cylinder(d=id, h=h); } }
module standoffs(pts, h=5, od=6, id=2.7) { for (p=pts) translate([p[0],p[1],0]) standoff(h, od, id); }
module holes_at(pts, d=3.4, h=10) { for (p=pts) translate([p[0],p[1],0]) hole(d, h); }
module chamfer_ring(d, c=0.4) { translate([0,0,-0.01]) cylinder(d1=d+2*c, d2=d, h=c); } // elephant-foot relief

// Sensor beam (cone) along +Y for collision checks with the chassis
module sensor_cone(half_angle=7.5, len=300, start_d=16) {
    rotate([-90,0,0]) cylinder(d1=start_d, d2=start_d+2*len*tan(half_angle), h=len);
}

// ---------------- Screws table ----------------
function m_clear(m) = m==2 ? 2.4 : m==2.5 ? 2.9 : m==3 ? 3.4 : m==4 ? 4.5 : 5.5;
function m_tap(m)   = m==2 ? 1.7 : m==2.5 ? 2.2 : m==3 ? 2.7 : m==4 ? 3.6 : 4.5;
function m_nut(m)   = m==2 ? 4.0 : m==2.5 ? 5.0 : m==3 ? 5.5 : m==4 ? 7.0 : 8.0;

// ================= MOTORS =================

// ---- NEMA steppers: mounting face centred at origin, on z=0, shaft +Z
function nema_frame(n)   = n==14 ? 35.2 : n==17 ? 42.3 : 56.4;
function nema_spacing(n) = n==14 ? 26.0 : n==17 ? 31.0 : 47.14;
function nema_boss(n)    = n==14 ? 22.0 : n==17 ? 22.0 : 38.1;
function nema_hole(n)    = n==23 ? 5.0 : 3.0;

module nema_body(n=17, len=40, shaft_len=24) {
    f = nema_frame(n);
    color("dimgray") translate([-f/2,-f/2,-len]) cube([f,f,len]);
    color("silver") cylinder(d=nema_boss(n), h=2);
    color("silver") difference() {
        cylinder(d=n==23?6.35:5, h=shaft_len);
        translate([-5, 2.0, 4]) cube([10,5,shaft_len]);  // D-flat
    }
}
// Cut into a plate lying on z=0..t : boss locator + screw clearance (+ optional slot for belt tension)
module nema_mount_cut(n=17, t=5, slot=0) {
    s = nema_spacing(n)/2;
    hull() for (dx=[0,slot]) translate([dx,0,0]) hole(nema_boss(n)+0.4, t);
    for (x=[-s,s], y=[-s,s]) hull() for (dx=[0,slot]) translate([x+dx,y,0]) hole(m_clear(n==23?5:3), t);
}

// ---- 28BYJ-48: can centre at origin, shaft +Z at y=+8 (offset), tabs along X
module byj48_body() {
    color("silver") translate([0,0,-19]) cylinder(d=28, h=19);
    color("silver") difference() {
        hull() for (x=[-17.5,17.5]) translate([x,0,-0.8]) cylinder(d=7, h=0.8);
        for (x=[-17.5,17.5]) translate([x,0,-2]) cylinder(d=4.2, h=4);
    }
    color("silver") translate([0,8,0]) cylinder(d=9, h=1.5);
    color("gold") translate([0,8,0]) intersection() { cylinder(d=5, h=11.5); translate([-1.5,-3,0]) cube([3,6,12]); }
    color("blue") translate([-8.5,-14-3,-19]) cube([17, 3+1, 16.5]); // wire box (VERIFY)
}
module byj48_mount_cut(t=4) {
    translate([0,8,0]) hole(9.6, t);                 // boss + shaft clearance
    for (x=[-17.5,17.5]) translate([x,0,0]) hole(m_clear(4)-0.4, t); // M4 / M3 with washer
}

// ---- Hobby servos -------------------------------------------------
// type: "sg90", "mg90s", "mg996r"  — origin at bottom-centre of the case,
// case long axis along X, output shaft at +X end side, +Z up.
function servo_dims(type) =
    // [L, W, H, tab_total, hole_sp_x, hole_sp_y, hole_d, tab_t, tab_bottom, shaft_from_end, boss_h]
    type=="sg90"   ? [22.8, 12.2, 22.7, 32.3, 27.8, 0,    2.0, 2.5, 15.9, 5.9, 4.0] :
    type=="mg90s"  ? [22.8, 12.2, 28.5, 32.5, 27.8, 0,    2.0, 2.5, 18.5, 5.9, 4.0] :
    /* mg996r / ds3218 / standard */
                     [40.7, 19.7, 42.9, 54.5, 49.5, 10.0, 4.5, 2.5, 26.5, 10.0, 4.0];

function servo_shaft_xy(type) = let(d=servo_dims(type)) [d[0]/2 - d[9], 0];

module servo_body(type="sg90") {
    d = servo_dims(type);
    color("royalblue") translate([-d[0]/2,-d[1]/2,0]) cube([d[0],d[1],d[2]]);
    color("royalblue") translate([-d[3]/2,-d[1]/2,d[8]]) cube([d[3],d[1],d[7]]);
    color("white") translate([d[0]/2-d[9],0,d[2]]) cylinder(d=d[1]*0.9, h=d[10]);
}
// Pocket through a plate of thickness t whose TOP face is at z=0; servo drops in from above,
// tabs rest on the plate top. Screw holes = self-tap pilots (or clearance if clear=true).
module servo_cut(type="sg90", t=3, tol=TOL, clear=false) {
    d = servo_dims(type);
    translate([-d[0]/2-tol, -d[1]/2-tol, -t-1]) cube([d[0]+2*tol, d[1]+2*tol, t+2]);
    hd = clear ? d[6]+0.3 : (d[6] >= 4 ? 3.6 : 1.7);
    for (sx=[-1,1], sy=(d[5]>0 ? [-1,1] : [0]))
        translate([sx*d[4]/2, sy*d[5]/2, -t]) hole(hd, t);
}

// ---- TT yellow gearmotor (VERIFY all) ------------------------------
// Origin = output shaft axis at the mounting face (z=0), body extends -Z (thickness 18.8);
// body length along +X (motor can side), shaft at x=0; 22.5 height along Y centred on shaft.
TT_L = 70; TT_H = 22.5; TT_T = 18.8; TT_SHAFT_FROM_FRONT = 11;
TT_HOLES_X = [20.0, 37.5];   // M3 through-holes from shaft along +X (VERIFY)
module tt_motor_body() {
    color("gold") translate([-TT_SHAFT_FROM_FRONT, -TT_H/2, -TT_T]) cube([TT_L, TT_H, TT_T]);
    color("white") for (z=[-TT_T-9, 0]) translate([0,0,z])
        intersection() { cylinder(d=5.4, h=9); translate([-1.85,-3,0]) cube([3.7,6,9]); }
}
module tt_motor_holes(t=4) {                 // for a vertical plate on z=0..t
    hole(7, t);                                // shaft + boss clearance
    for (x=TT_HOLES_X) translate([x,0,0]) hole(3.4, t);
}
// TT double-D hub bore for a printed wheel (z from 0)
module tt_shaft_bore(h=10, tol=0.1) {
    intersection() { cylinder(d=5.4+2*tol, h=h); translate([-(3.7+2*tol)/2, -4, 0]) cube([3.7+2*tol, 8, h]); }
}

// ---- N20 gearmotor: origin = shaft axis at gearbox face, body -Z ----
module n20_body(motor_len=15, encoder=false) {
    color("silver") translate([-6,-5,-9]) cube([12,10,9]);
    color("silver") translate([0,0,-9-motor_len]) intersection() { cylinder(d=12, h=motor_len); translate([-6,-5,0]) cube([12,10,motor_len]); }
    if (encoder) color("green") translate([-6,-6,-9-motor_len-8.5]) cube([12,12,8.5]);
    color("white") intersection() { cylinder(d=3, h=10); translate([-1.5,-1.5,0]) cube([3,2.5+0.5,10]); }
}
// Clamp pocket for the N20 gearbox (12x10) in a block, axis along Z
module n20_pocket(len=24, tol=0.15) { translate([-6-tol,-5-tol,-len]) cube([12+2*tol, 10+2*tol, len+0.01]); }
module n20_d_bore(h=8, tol=0.1) { intersection() { cylinder(d=3+2*tol, h=h); translate([-2,-1.5-tol,0]) cube([4,2.5+2*tol,h]); } }

// ---- JGB37-520: origin = gearbox centre at face, shaft offset +X 7 ----
module jgb37_body(len=55) {
    color("silver") translate([0,0,-len]) cylinder(d=37, h=len);
    color("silver") translate([7,0,0]) cylinder(d=12, h=5);
    color("white") translate([7,0,0]) cylinder(d=6, h=20);
}
module jgb37_mount_cut(t=4) {
    translate([7,0,0]) hole(12.6, t);
    for (a=[0:60:300]) rotate(a+30) translate([15.5,0,0]) hole(3.4, t);  // 6x M3 on 31 PCD (VERIFY angle)
}
// ---- JGA25-370: shaft centred, 2x M3 17 apart ----
module jga25_mount_cut(t=4, spacing=17) { hole(7.5, t); for (x=[-1,1]) translate([x*spacing/2,0,0]) hole(3.4, t); }

// ================= DRIVERS & BOARDS =================
// Generic rectangular PCB with corner-inset holes
module pcb_body(size, t=1.6, holes=[], hole_d=3, comp_h=10, col="green") {
    color(col) difference() {
        cube([size[0], size[1], t]);
        for (p=holes) translate([p[0],p[1],-1]) cylinder(d=hole_d, h=t+2);
    }
    color(col, 0.25) translate([0,0,t]) cube([size[0], size[1], comp_h]);
}
// Hole lists (origin = PCB lower-left corner)
UNO_HOLES   = [[13.97,2.54],[15.24,50.8],[66.04,7.62],[66.04,35.56]];
UNO_SIZE    = [68.6, 53.3];
MEGA_HOLES  = concat(UNO_HOLES, [[90.17,50.8],[96.52,2.54]]);
PI4_SIZE    = [85, 56];
PI4_HOLES   = [[3.5,3.5],[61.5,3.5],[3.5,52.5],[61.5,52.5]];
PIZERO_HOLES= [[3.5,3.5],[61.5,3.5],[3.5,26.5],[61.5,26.5]];
PICO_SIZE   = [51, 21];
PICO_HOLES  = [[2.0,4.8],[49.0,4.8],[2.0,16.2],[49.0,16.2]];
L298N_SIZE  = [43, 43];
L298N_HOLES = [[2.75,2.75],[40.25,2.75],[2.75,40.25],[40.25,40.25]];   // VERIFY
PCA9685_SIZE= [62.5, 25.4];
PCA9685_HOLES=[[3.25,3.2],[59.25,3.2],[3.25,22.2],[59.25,22.2]];       // VERIFY
LM2596_SIZE = [43, 21];
LM2596_HOLES= [[6.5,2.5],[36.5,18.5]];                                  // diagonal pair, VERIFY
SSD1306_SIZE= [27.3, 27.8];
SSD1306_HOLES=[[1.9,2.0],[25.4,2.0],[1.9,25.8],[25.4,25.8]];            // VERIFY

module uno_body()  { pcb_body(UNO_SIZE, holes=UNO_HOLES, hole_d=3.2, comp_h=12, col="teal");
                     color("silver") translate([-6.35,31.75,1.6]) cube([16,12.06,10.9]);   // USB-B
                     color("black")  translate([-1.9,3.3,1.6]) cube([13.7,8.9,11]); }     // DC jack
module uno_usb_cut(wall=3, tol=0.6) { translate([-wall-1, 31.75-tol, 1.6-tol]) cube([wall+2, 12.06+2*tol, 10.9+2*tol]); }
module uno_jack_cut(wall=3, tol=0.6) { translate([-wall-1, 3.3-tol, 1.6-tol]) cube([wall+2, 8.9+2*tol, 11+2*tol]); }

// StepStick driver (A4988/DRV8825/TMC22xx) on headers, origin lower-left of PCB
module stepstick_body() { color("purple") cube([15.24, 20.32, 1.6]); color("silver") translate([2,4,1.6]) cube([11,11,10]); }

// ================= SENSORS =================
// HC-SR04: origin = PCB centre, PCB in XY plane on z=0, transducers +Z
module hcsr04_body() {
    color("blue") translate([-22.5,-10,0]) cube([45,20,1.6]);
    color("silver") for (x=[-13,13]) translate([x,0,1.6]) cylinder(d=16, h=12);
    color("silver") translate([-5.25,6.5,1.6]) cube([10.5,3.6,4.5]); // crystal (VERIFY)
    color("black")  translate([-5.08,-10,-2.5]) cube([10.16,2.5,2.5]); // header
}
// Front-panel cut: two transducer bores (Ø16 + tol), through a wall on z=0..t
module hcsr04_front_cut(t=3, tol=0.25, spacing=26) {
    for (x=[-spacing/2, spacing/2]) translate([x,0,0]) { hole(16+2*tol, t, comp=0); translate([0,0,t-0.5]) cylinder(d1=16+2*tol, d2=16+2*tol+1.5, h=0.51); }
}
// MPU6050 GY-521: origin lower-left of PCB
module mpu6050_body() { color("navy") difference() { cube([21.2,16.4,1.6]); for (x=[3,18.2]) translate([x,13.4,-1]) cylinder(d=3,h=4); }
                         color("red") translate([7,4,1.6]) linear_extrude(0.2) text("X->", size=3); }
module vl53l0x_body() { color("purple") cube([25,10.7,1.6]); color("black") translate([10.5,3.5,1.6]) cube([4.4,2.4,1]); }
module ssd1306_body() { pcb_body(SSD1306_SIZE, holes=SSD1306_HOLES, hole_d=2, comp_h=0.01, col="darkblue");
                        color("black") translate([0.3,4.0,1.6]) cube([26.7,19.3,1.6]); }
// Bezel window for SSD1306 in a panel (z=0..t), origin = PCB lower-left
module ssd1306_window_cut(t=2, margin=0.5) { translate([(27.3-21.74)/2-margin, 27.8-4.7-10.86-margin-3, -1]) cube([21.74+2*margin, 10.86+2*margin, t+2]); }

// ================= POWER =================
// 18650 cradle cut: cells along X, n in parallel rows (pitch 21), origin at first cell axis start
module cell18650_cut(n=2, len=70, d=18.6) {
    for (i=[0:n-1]) translate([0, i*21, 0]) rotate([0,90,0]) cylinder(d=d, h=len, $fn=64);
}
// Commercial 2x18650 holder (approx 77 x 41 x 20; VERIFY) - pocket
module holder2x18650_cut(h=21, tol=0.4) { translate([-tol,-tol,0]) cube([77+2*tol, 41+2*tol, h]); }

// ================= MECHANICAL =================
// Bearing pocket (press), opening at z=0 going +Z depth w, with lead-in chamfer
module bearing_pocket(od=22, w=7, fit=0.1) {
    cylinder(d=od+fit, h=w+0.01, $fn=96);
    translate([0,0,-0.01]) cylinder(d1=od+fit+0.8, d2=od+fit, h=0.4, $fn=96);
}
function gt2_pitch_d(teeth) = teeth*2/PI;
// Printed housing for a 12 mm steel/plastic ball (separate part, bolts to plate underside
// with 2x M3 at +-12 mm). Origin = plate underside, housing hangs -Z.
// `clearance` = plate underside to floor (use caster_clearance() / robot_calc.py).
// The ball snaps in from below (opening 11.7 < 12, 4 slits give flex). Print flange-down.
module ball_caster_12(clearance=21.25, ball=12) {
    hb = clearance - ball/2 + 2;   // housing height: bottom face 2 mm below ball centre
    zc = -(clearance - ball/2);    // ball centre
    assert(hb >= 6, "clearance too small for 12 mm ball caster");
    difference() {
        union() {
            translate([0,0,-hb]) cylinder(d=ball+5, h=hb);
            translate([-16,-5,-3]) cube([32,10,3]);                    // flange
        }
        translate([0,0,zc]) sphere(d=ball+0.4, $fn=64);
        translate([0,0,zc]) cylinder(d=ball+0.4, h=ball/2+0.2);       // relief above ball
        for (a=[0,90]) rotate(a) translate([-0.6,-ball,-hb-1]) cube([1.2, 2*ball, 4]); // snap slits
        for (x=[-12,12]) translate([x,0,-3]) hole(3.4, 3);
    }
    %translate([0,0,zc]) sphere(d=ball);
}
// Plate-underside-to-floor gap for a wheel of diameter wd whose axle is `axle_below`
// mm BELOW the plate underside (negative if the axle is above the underside).
function caster_clearance(wd, axle_below) = wd/2 + axle_below;
