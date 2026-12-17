// 45deg chamfered ledge (OK), 70deg-from-vertical slope (should warn), 6mm horizontal hole (OK)
difference(){
  union(){
    cube([30,20,10]);
    // 45 deg chamfer support under a ledge
    translate([30,0,0]) rotate([90,0,0]) translate([0,0,-20]) linear_extrude(20) polygon([[0,5],[5,10],[0,10]]);
    // shallow overhang: 20 deg above horizontal
    translate([0,25,0]) cube([10,15,4]);
    translate([10,25,4]) rotate([90,0,0]) translate([0,0,-15]) linear_extrude(15) polygon([[0,0],[14,5],[0,5]]);
  }
  translate([-1,10,5]) rotate([0,90,0]) cylinder(d=6,h=40,$fn=48);
}
