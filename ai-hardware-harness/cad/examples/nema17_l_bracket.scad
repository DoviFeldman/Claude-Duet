// NEMA17 L-bracket — motor face on the vertical plate, base screws to a deck / 2020 extrusion.
// SLOT > 0 makes the motor holes slotted along X for belt tensioning.
include <../harness.scad>

T_FACE = 5;          // face plate thickness (keeps M3 engagement <= 4.5 mm with M3x10 + washer)
T_BASE = 5;
SLOT   = 4;          // belt-tension travel (mm), 0 for fixed
BASE_D = 30;         // base depth
FRAME  = nema_frame(17);
W      = FRAME + 2*SLOT + 6;
H      = FRAME + T_BASE + 2;

difference() {
    union() {
        cube([W, T_FACE, H]);                         // face (XZ plane)
        cube([W, BASE_D, T_BASE]);                    // base
        for (x=[0, W-5]) translate([x,0,0])           // side gussets
            hull() { cube([5, T_FACE, H*0.7]); cube([5, BASE_D, T_BASE]); }
    }
    // motor pattern, centred on face; Z of cut -> -Y (through face)
    translate([W/2 - SLOT/2, 0, T_BASE + 2 + FRAME/2]) rotate([-90,0,0])
        nema_mount_cut(17, t=T_FACE, slot=SLOT);
    // base slots for M5 (2020 T-nuts) or M3
    for (x=[W*0.25, W*0.75]) translate([x, T_FACE + (BASE_D-T_FACE)/2 + 1, 0])
        hull() for (dy=[-4,4]) translate([0,dy,0]) hole(5.5, T_BASE);
}
%translate([W/2, T_FACE, T_BASE + 2 + FRAME/2]) rotate([90,0,0]) nema_body(17, 40);   // shaft exits -Y
