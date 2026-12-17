// 2WD robot chassis — 2x TT motor (1:48), 65 mm wheels, 12 mm ball caster,
// L298N (or TB6612 on adapter), Arduino Uno, 2x18650 holder, HC-SR04 front.
// Every interface comes from harness.scad. Set PART to export each STL.
//
// Physics (tools/robot_calc.py drive --mass 0.75 --wheel-d 65 --motors 2 --slope 5 --crr 0.03):
//   ~0.75 kg robot -> 0.20 kg*cm per motor (5 deg, 0.5 m/s^2); TT 1:48 (0.8 kg*cm) = 3.9x margin.
//   At 1.2 kg on a 10 deg ramp it FAILS (1.6x) -> use JGA25 or N20-100rpm.
//   Caster: axle sits 11.75 below plate -> plate is 44.25 mm off the floor; printed caster fills it. Use 1:120 TT if you add >0.5 kg payload or 10 deg ramps.
// Print: plate PETG/PLA 4 mm, 30% infill; brackets PETG, 5 walls, lay tab flat.
// Hardware: 4x M3x30 + nuts (motors), 8x M3x10 + nuts (brackets), 2x M3x10 (caster),
//           2x M3x10 (sensor bracket), 4x M3x8 self-tap (Uno), 4x M3x8 (L298N).
include <../harness.scad>

PART = "assembly";   // assembly | plate | bracket | caster | sonar_mount | wheel

// ---- parameters ----
PLATE_W = 120; PLATE_Y0 = -70; PLATE_Y1 = 105; PLATE_T = 4;
AXLE_Y  = -35;                 // put the axle under the battery (CoG near drive wheels)
MOTOR_X = 60;                  // x of motor outer face (shaft exits here)
TT_GAP_TOP = 0.5;              // motor top to plate underside
AXLE_BELOW = 22.5/2 + TT_GAP_TOP;           // axle below plate underside (TT shaft ~mid height, VERIFY)
WHEEL_D = 65;
CLEARANCE = caster_clearance(WHEEL_D, AXLE_BELOW);   // = 20.75 mm floor to plate underside
BR_T = 4;                      // bracket tab thickness
CASTER_Y = 70;
SONAR_Y = PLATE_Y1 - 8;        // front bracket foot position
UNO_ORIGIN = [-UNO_SIZE[0]/2, 33];
L298N_ORIGIN = [-L298N_SIZE[0]/2, -16];
BATT_ORIGIN = [-77/2, -62];    // 2x18650 holder 77 x 41

// Bracket foot screw positions (plate coordinates, right side; mirrored left)
function bracket_foot_pts() = [[MOTOR_X-TT_T()-BR_T-7, AXLE_Y-8], [MOTOR_X-TT_T()-BR_T-7, AXLE_Y+38]];
function TT_T() = 18.8;

// ---------------- plate ----------------
module plate() {
    difference() {
        union() {
            translate([-PLATE_W/2, PLATE_Y0, 0]) rounded_box([PLATE_W, PLATE_Y1-PLATE_Y0, PLATE_T], r=6);
            translate([0,0,PLATE_T]) {
                translate(UNO_ORIGIN) standoffs(UNO_HOLES, h=5, od=6, id=m_tap(3));
                translate(L298N_ORIGIN) standoffs(L298N_HOLES, h=4, od=6, id=m_tap(3));
                // battery holder rim (3 mm tall)
                translate(BATT_ORIGIN) difference() {
                    translate([-2.4,-2.4,0]) cube([77+4.8, 41+4.8, 3]);
                    translate([-0.4,-0.4,-1]) cube([77.8, 41.8, 5]);
                }
            }
        }
        // bracket screws (both sides)
        for (m=[0,1]) mirror([m,0,0]) for (p=bracket_foot_pts()) translate([p[0],p[1],0]) hole(3.4, PLATE_T);
        // caster screws
        for (x=[-12,12]) translate([x, CASTER_Y, 0]) hole(3.4, PLATE_T);
        // sonar bracket screws
        for (x=[-12,12]) translate([x, SONAR_Y, 0]) hole(3.4, PLATE_T);
        // wire pass-throughs near motors + centre
        for (x=[-16,16]) translate([x, AXLE_Y+12, 0]) hull() for (dy=[0,10]) translate([0,dy,0]) hole(8, PLATE_T);
        translate([0, 8, 0]) hull() for (dx=[-8,8]) translate([dx,0,0]) hole(8, PLATE_T);
        // zip-tie slots for the battery holder
        for (x=[-20,20], y=[BATT_ORIGIN[1]+8, BATT_ORIGIN[1]+33]) translate([x, y, -1]) cube([3, 5, PLATE_T+2], center=false);
        // weight-reduction / mounting grid (M3 on 10 mm pitch at the front)
        for (x=[-50:10:50]) if (abs(x) > 40) for (y=[20:10:80]) translate([x,y,0]) hole(3.4, PLATE_T);
    }
}

// ---------------- motor L-bracket (right side, in plate coords) ----------------
module bracket() {
    xo = MOTOR_X - TT_T();            // outer face of bracket = motor back face
    difference() {
        union() {
            // vertical tab: YZ plane, x from xo-BR_T to xo
            translate([xo-BR_T, AXLE_Y-15, -(AXLE_BELOW+13)]) cube([BR_T, 60, AXLE_BELOW+13]);
            // foot under plate (z -4..0), extending inward
            translate([xo-BR_T-14, AXLE_Y-15, -4]) cube([14, 60, 4]);
            // gussets
            for (y=[AXLE_Y-15, AXLE_Y+42]) translate([xo-BR_T, y, -4]) rotate([90,0,0]) translate([0,0,-3])
                linear_extrude(3) polygon([[0,0],[-12,0],[0,-14]]);
        }
        // motor holes: shaft stub + 2x M3 (TT local -> plate coords)
        translate([xo-BR_T, AXLE_Y, -AXLE_BELOW]) rotate([0,90,0]) {
            translate([0,0,0]) hole(7, BR_T);
            for (x=TT_HOLES_X) translate([0, x, 0]) hole(3.4, BR_T);
        }
        // foot screws
        for (p=bracket_foot_pts()) translate([p[0], p[1], -4]) hole(3.4, 4);
    }
}

// ---------------- front sonar bracket (HC-SR04) ----------------
SONAR_Z = PLATE_T + 16;   // transducer axis height above plate underside
module sonar_mount() {
    wall_y = PLATE_Y1 - 3;        // wall front face flush with plate front
    difference() {
        union() {
            translate([-25, SONAR_Y-6, PLATE_T]) cube([50, wall_y-SONAR_Y+6+3, 3]);       // foot
            translate([-25, wall_y, PLATE_T]) cube([50, 3, SONAR_Z-PLATE_T+12]);          // wall
        }
        for (x=[-12,12]) translate([x, SONAR_Y, PLATE_T]) hole(3.4, 3);
        // transducer bores through wall (Z of cut -> +Y)
        translate([0, wall_y, SONAR_Z]) rotate([-90,0,0]) hcsr04_front_cut(t=3);
    }
}

// ---------------- printed wheel (TT double-D hub), print flat ----------------
module wheel(d=WHEEL_D, w=20) {
    difference() {
        union() {
            cylinder(d=d-6, h=w);                                   // rim (TPU tyre adds 3 mm)
            cylinder(d=14, h=w+3);                                   // hub boss
        }
        // tyre groove for TPU/O-ring tyre
        translate([0,0,w/2]) rotate_extrude() translate([d/2-3, 0]) circle(r=2);
        translate([0,0,-0.01]) tt_shaft_bore(h=w+4, tol=0.1);
        for (a=[0:60:300]) rotate(a) translate([(d-6)/2*0.55, 0, -1]) cylinder(d=12, h=w+2);   // spokes
        translate([0,0,w+3-1.5]) cylinder(d=6, h=2);              // screw head (M2x8 into shaft)
    }
}

// ---------------- assembly view ----------------
module assembly() {
    color("lightgray") plate();
    for (m=[0,1]) mirror([m,0,0]) {
        color("orange") bracket();
        // motor: local (x along body, y height, z = shaft out) -> world (+Y, +Z, +X)
        translate([MOTOR_X, AXLE_Y, -AXLE_BELOW])
            multmatrix([[0,0,1,0],[1,0,0,0],[0,1,0,0],[0,0,0,1]]) tt_motor_body();
        color("black", 0.6) translate([MOTOR_X+2, AXLE_Y, -AXLE_BELOW]) rotate([0,90,0]) cylinder(d=WHEEL_D, h=26);
    }
    color("orange") translate([0, CASTER_Y, 0]) ball_caster_12(CLEARANCE);
    color("orange") sonar_mount();
    // PCB behind the wall, transducer fronts flush with wall front (no horn effect)
    translate([0, PLATE_Y1-3-10.6, SONAR_Z]) rotate([-90,0,0]) hcsr04_body();
    translate([UNO_ORIGIN[0], UNO_ORIGIN[1], PLATE_T+5]) uno_body();
    translate([L298N_ORIGIN[0], L298N_ORIGIN[1], PLATE_T+4]) pcb_body(L298N_SIZE, holes=L298N_HOLES, comp_h=23, col="red");
    color("darkgreen", 0.6) translate([BATT_ORIGIN[0], BATT_ORIGIN[1], PLATE_T]) cube([77, 41, 20]);
    %translate([0, PLATE_Y1+3, SONAR_Z]) sensor_cone(7.5, 400);
    // floor reference
    %translate([-100, -100, -CLEARANCE-0.5]) cube([200, 220, 0.5]);
}

echo(str("Plate underside to floor (caster must fill): ", CLEARANCE, " mm"));
echo(str("Overall width over wheels: ", 2*(MOTOR_X+2+26), " mm"));

if (PART=="assembly") assembly();
else if (PART=="plate") plate();
else if (PART=="bracket") rotate([0,-90,0]) bracket();        // print tab-flat
else if (PART=="caster") rotate([180,0,0]) ball_caster_12(CLEARANCE);
else if (PART=="sonar_mount") rotate([90,0,0]) sonar_mount();
else if (PART=="wheel") wheel();
