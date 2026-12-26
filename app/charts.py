"""Vega-Lite specifications rendered by Streamlit's built-in frontend."""
import pandas as pd

import metrics as m

BLUE, ORANGE = "#006C63", "#C24128"


def week_label(week):
    start = pd.Timestamp("2026-08-03") + pd.Timedelta(weeks=int(week)-1)
    return f"Week {week} ({start.day} {start:%b})"


def field(name, kind="quantitative", title=None, **opts):
    return dict(field=name, type=kind, title=title or name.replace("_"," ").capitalize(), **opts)


def chart(data, layers, height=290):
    # Inline values keep each plot self-contained, including in WebAssembly.
    import json
    return dict(data=dict(values=json.loads(data.to_json(orient="records",date_format="iso"))),
                height=height, layer=layers,
                config=dict(view=dict(stroke=None),axis=dict(gridColor="#E3EAED",labelFontSize=14,titleFontSize=14,labelColor="#253553",titleColor="#14213E",titlePadding=12),
                            legend=dict(orient="top",labelLimit=240,labelFontSize=14,titleFontSize=14,symbolSize=130)))


def mark(kind, **encoding):
    return dict(mark=kind, encoding=encoding)


def rule(axis, value):
    return mark(dict(type="rule",strokeDash=[5,4],color="#68778b"),**{axis:dict(datum=float(value))})


def line(data,x,y,title,group=None,interval=None,threshold=None,temporal=False):
    horizontal=field(x,"temporal" if temporal else "ordinal",axis=dict(labelAngle=0,labelOverlap=True))
    vertical=field(y,title=title)
    tooltip=[field(x,horizontal["type"]),field(y,title=title)]
    enc=dict(x=horizontal,y=vertical,tooltip=tooltip)
    if group:
        enc["color"]=field(group,"nominal",scale=dict(range=[BLUE,ORANGE,"#007866","#B22860"]))
        tooltip.append(field(group,"nominal"))
    layers=[]
    if interval:
        low,high=interval
        tooltip.extend([field(low),field(high)])
        layers.append(mark(dict(type="area" if temporal else "rule",opacity=.17 if temporal else .75,color=BLUE),
                           x=horizontal,y=field(low,title=title),y2={"field":high}))
    layers.append(mark(dict(type="line",point=False if temporal else dict(filled=True,size=65,stroke="white",strokeWidth=1.3),strokeWidth=3,color=BLUE),**enc))
    if threshold is not None:
        layers.extend([rule("y",threshold),rule("y",0)])
    return chart(data,layers)


def axis(metric):
    sample=m.show(metric,1.0)
    return m.METRICS[metric]+(" (%)" if "%" in sample else " (₹)" if "₹" in sample else "")


def trend(data,metric):
    return line(data.rename(columns={"dim":"week"}),"week",metric,axis(metric),
                "series" if "series" in data else None)


def bars(data,metric):
    data=data.assign(label=[m.show(metric,v) for v in data[metric]])
    return chart(data,[mark(dict(type="bar",cornerRadiusEnd=5,height={"band":0.58}),
        color=dict(condition=dict(test=f"datum.{metric} < 0",value=ORANGE),value=BLUE),
        x=field(metric,title=axis(metric)),y=field("dim","nominal",sort=None,axis=dict(title=None)),
        tooltip=[field("dim","nominal","Selection"),field("label","nominal",m.METRICS[metric])])],230)


def lift(weekly,needed):
    table=weekly.copy()
    table[["lift","lift_lo","lift_hi"]]*=100
    return line(table,"week","lift","Order lift (%) · dashed line shows break-even",
                interval=("lift_lo","lift_hi"),threshold=100*needed)


def weekly_margin(table):
    return line(table,"week","diff","Change per user (₹)",interval=("lo","hi"))


def comparison(table,dim,value,group=None):
    enc=dict(y=field(dim,"nominal",sort=None,axis=dict(labelLimit=230)),
             tooltip=[field(dim,"nominal"),field(value),field("lo"),field("hi")])
    if group:
        enc["yOffset"]=field(group,"nominal")
        enc["color"]=field(group,"nominal",scale=dict(range=[BLUE,ORANGE]))
        enc["tooltip"].append(field(group,"nominal"))
    return chart(table,[rule("x",0),
        mark("rule",x=field("lo",title="Contribution (₹)"),x2=dict(field="hi"),**enc),
        mark(dict(type="point",filled=True,size=85),x=field(value,title="Contribution (₹)"),**enc)])


def scenarios(table):
    return comparison(table,"city","margin_per_order","scenario")


def options(table):
    return comparison(table,"option","value")


def waterfall(gap):
    frame=gap.copy()
    frame["end"]=frame.inr_per_order.cumsum()
    frame["start"]=frame.end-frame.inr_per_order
    frame.loc[frame.index[-1],["start","end"]]=[0,frame.inr_per_order.iloc[-1]]
    return chart(frame,[rule("x",0),mark("bar",y=field("step","nominal",sort=None),
        x=field("start",title="Contribution per order (₹)"),x2=dict(field="end"),
        color=dict(condition=dict(test="datum.inr_per_order < 0",value=ORANGE),value=BLUE),
        tooltip=[field("step","nominal"),field("inr_per_order")])])


def forecast(history,future):
    data=pd.concat([history.assign(series="Actual"),future.assign(series="Forecast")],ignore_index=True)
    data["date"]=pd.to_datetime(data.date)
    return line(data,"date","orders","Orders per night","series",("lo80","hi80"),temporal=True)


def margin_heatmap(table):
    enc=dict(x=field("hour_band","ordinal",axis=dict(labelAngle=-25)),y=field("city","nominal"),
             tooltip=[field("city","nominal"),field("hour_band","nominal"),field("contribution_margin")])
    return chart(table,[mark("rect",color=field("contribution_margin",legend=None,
            scale=dict(domainMid=0,range=["#ff9987","#f6faf9","#75d8b2"])),**enc),
            mark(dict(type="text",fontSize=14,fontWeight=600,color="#132749"),text=field("contribution_margin",format=".2f"),**enc)],220)


def return_rates(table):
    return line(table.assign(percent=table.return_rate*100),"weeks_later","percent","Return rate (%)","group")


def transfer(curve,crossover):
    data=curve.rename_axis("transfer_pct").reset_index().melt("transfer_pct",var_name="plan",value_name="margin")
    spec=line(data,"transfer_pct","margin","Eight-week contribution (₹)","plan")
    for layer in spec["layer"]:
        layer["encoding"]["x"]=field("transfer_pct",title="Displaced orders retained (%)")
    spec["layer"].append(rule("x",100*crossover))
    return spec


def balance(frame):
    return chart(frame,[rule("x",0),mark("bar",x=field("smd",title="Standardized difference"),
        y=field("feature","nominal"),tooltip=[field("feature","nominal"),field("smd")])],240)
