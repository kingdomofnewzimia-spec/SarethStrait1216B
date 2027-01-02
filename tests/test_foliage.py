"""Check the game's seeded first-person vegetation on controlled terrain."""

import subprocess
from pathlib import Path


def test_foliage():
    game = Path(__file__).resolve().parents[1] / "index.html"
    source = game.read_bytes().split(b"window.FirstPerson=(()=>{", 1)[1].decode()
    helpers = source[source.index("const $=s=>document"):source.index("function noiseMap()")]
    plants = source[source.index("// Atlas rows group"):source.index("const foliageAtlas=")]
    checks = r"""
    const assert = require('node:assert/strict');
    let distance = 6, elevation = 1;
    const coast = () => distance, terrain = () => elevation;
    function sample(region, offset=0, aerial=false) {
        districts[0][2] = region;
        const out = [];
        const clear = (x,y,r) => Math.abs(y-500) > .4+r;
        growStands(500+offset,500,clear,(x,y,h,id,tree,autumn) => {
            assert(Math.abs(y-500) > .4);
            assert(h>0 && id>=0 && id<48);
            out.push({x,y,h,species:Math.floor(id)%24,tree,autumn});
        }, aerial);
        return out;
    }
    const has = (plants, id) => plants.some(p=>p.species===id);
    const trees = plants => plants.filter(p=>p.tree);
    const forest = sample('gloom'), open = sample('plains'), dry = sample('desert_basin');
    assert(trees(forest).length > 3*trees(open).length);
    assert(trees(open).length > trees(dry).length);
    assert(has(forest,oak) && has(forest,fern) && !has(forest,palm));
    const canopy = trees(forest);
    const fraction = fn => canopy.filter(p=>fn(p.autumn)).length / canopy.length;
    assert(fraction(t=>t>0)>.95);
    assert(fraction(t=>t>0 && t<.36)>.2);
    assert(fraction(t=>t>=.36 && t<.74)>.2);
    assert(fraction(t=>t>=.74)>.2);
    assert(forest.every(p=>p.species!==rock || p.autumn===0));
    assert(open.concat(dry).every(p=>p.autumn===0));
    // The additional ground colour channel must never change a bank distance.
    const banks = Uint8Array.from({length:W*H},(_,i)=>i%256);
    districts[0][2]='gloom';
    districts.push([800,500,'plains']);
    const packed = shoreAndWoods(banks);
    assert(banks.every((v,i)=>packed[2*i]===v));
    assert.equal(packed[2*(500*W+500)+1],255);
    assert.equal(packed[2*(500*W+800)+1],0);
    districts.pop();
    assert(has(dry,thorn) && has(dry,sage) && !has(dry,reed) && !has(dry,date));
    assert(has(sample('southern_coast'),palm));
    assert(has(sample('normark'),fir));
    assert.deepEqual(sample('gloom',0,true),trees(forest));
    const shared = plants => plants.filter(p=>Math.abs(p.x-501)<5 && Math.abs(p.y-500)<5);
    assert.deepEqual(shared(sample('gloom',4)),shared(forest));
    distance = .7;
    assert(has(sample('haifan_wetland'),reed));
    assert(has(sample('desert_basin'),date));
    distance = .2;
    assert.equal(trees(sample('odiferae')).length,0);
    distance = -.2;
    assert.equal(sample('gloom').length,0);
    distance = 6;
    elevation = 6.7;
    assert(has(sample('snowholme'),spruce));
    elevation = 10;
    assert.equal(sample('gloom').length,0);
    console.log("Regional vegetation, canopy density, persistence, road buffer, banks and treeline passed");
    """
    subprocess.run(["node"], check=True, text=True,
                   input="const CITIES=[{x:500,y:500}];\n" + helpers + plants + checks)


if __name__ == "__main__":
    test_foliage()
