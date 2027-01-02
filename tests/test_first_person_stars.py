"""Check the actual first-person sky at midday, twilight and night."""

import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright


def test_first_person_stars():
    source = (Path(__file__).resolve().parents[1] / "index.html").read_text()
    def part(a, b):
        start = source.index(a)
        return source[start:source.index(b, start)]

    # Run the shipped programs in isolation so trees, terrain and UI cannot
    # affect the brightness counts. Hold the camera and weather still.
    code = "\n".join([
        part("function straitLight(m=", "function syncStraitClock()"),
        part("const common=`#version 300 es", "// The camera rotates"),
        part("const starVert=common+", "const landVert=common+"),
        part("const noiseSeed=n=>", "function noiseMap()"),
        part(" function shader(t,s){", " let sky=program(quad,skyFrag)"),
        part(" function hardware(verts){", " const boat=hardware(parts.boat())"),
        part("const daytime=()=> {", "function label(id,text)"),
    ])
    test = """
    const PI=Math.PI,state={},daylightSchedule=()=>({rise:360,set:1080}),deliveryDate=()=>0
    const chartPrefs={movingSun:true,sunCycle:true,night:80}
    const canvas=document.createElement("canvas")
    const w=canvas.width=520,h=canvas.height=320
    const gl=canvas.getContext("webgl2",{alpha:false,antialias:false})
    const field=starCatalogue(),copy=starCatalogue(),stars=hardware(field)
    if(!field.every((v,i)=>v===copy[i]))throw Error("Star catalogue changed")
    const source=program(starVert,starFrag),sky=program(quad,skyFrag)
    gl.activeTexture(gl.TEXTURE3)
    gl.bindTexture(gl.TEXTURE_2D,gl.createTexture())
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]))
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST)
    function read(hour,clouds,storm,draw){
        state.hour=hour
        const [az,el,warm,,night,dark]=daytime()
        function bind({p,loc:l}){
            gl.useProgram(p)
            gl.uniform1f(l.night,night);gl.uniform1f(l.darkness,dark);gl.uniform1f(l.amber,warm)
            gl.uniform1f(l.mirror,1);gl.uniform2f(l.size,w,h);gl.uniform2f(l.lens,.95,.58)
            gl.uniform2f(l.fwd,-1,0);gl.uniform2f(l.tilt,Math.cos(.42),Math.sin(.42))
            gl.uniform3f(l.sun,0,.8,.6);gl.uniform4f(l.weatherSky,0,clouds,0,0);gl.uniform1f(l.storm,storm)
        }
        gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT)
        gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE)
        bind(source);gl.bindVertexArray(stars.vao)
        if(draw)gl.drawArrays(gl.POINTS,0,stars.n)
        gl.bindVertexArray(null);gl.blendFuncSeparate(gl.ONE,gl.SRC_ALPHA,gl.ZERO,gl.ONE)
        bind(sky);gl.drawArrays(gl.TRIANGLES,0,3)
        const data=new Uint8Array(w*h*4)
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,data)
        if(gl.getError())throw Error("Sky GL error")
        return data
    }
    function visible(hour,clouds=0,storm=0){
        const lit=read(hour,clouds,storm,true),base=read(hour,clouds,storm,false)
        let n=0
        for(let i=0;i<lit.length;i+=4)if(lit[i+1]-base[i+1]>14)n++
        return n
    }
    const counts=[visible(12),visible(6),visible(18),visible(0),visible(0,1),visible(0,0,1)]
    chartPrefs.night=40
    return counts.concat(visible(0))
    """
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            page = browser.new_page()
            counts = page.evaluate("()=>{" + code + "\n" + test + "}")
            day, dawn, sunset, night, clouds, storm, soft = counts
            assert 0 < day < dawn < night and day < sunset < night, counts
            assert night > 1000 and clouds < night / 4 and storm == 0, counts
            assert abs(soft - night) < night * .05, counts
            print("Star visibility by time of day and weather passed", counts)
        finally:
            browser.close()


if __name__ == "__main__":
    test_first_person_stars()
