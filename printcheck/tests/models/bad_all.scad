// every classic mistake in one part
cube([30,20,10]);                                // base
translate([0,0,10]) cube([5,20,20]);             // post
translate([5,0,25]) cube([25,20,3]);             // flat 25 mm cantilever off the post
translate([40,0,0]) cube([0.25,20,15]);          // wall thinner than a nozzle line -> lost feature
translate([50,5,8]) cube([5,5,5]);               // floating block
translate([10,30,0]) cylinder(d=1.2,h=25,$fn=24);// fragile pin
translate([0,45,0]) { cube([5,10,12]); translate([35,0,0]) cube([5,10,12]); translate([0,0,12]) cube([40,10,2]); } // 30 mm bridge
