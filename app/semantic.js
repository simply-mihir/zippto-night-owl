// Browser-native query planner. This module has no network, DOM or code-evaluation
// access. It consumes only the released counts, sums and buyer intersections.
const NightOwl = (() => {
  'use strict';
  const reject = reason => { throw new RangeError(reason); };
  const num = (n,d=0) => n.toLocaleString('en-IN',{minimumFractionDigits:d,maximumFractionDigits:d});
  const sum = (rows,k) => rows.reduce((s,x)=>s+x[k],0);
  const unique = a => [...new Set(a)];
  const cities = ['bengaluru','mumbai','gurugram','hyderabad'];
  const period = ['day','night','all hours'];
  const arms = ['control','free delivery','both groups'];
  const numbers = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen'.split(' ');
  // Bind statistics before mapping transaction nouns to orders.
  const words = [
    [/nighttime|night time|overnight|midnight to 4 am|after midnight|nights/g,'night'],
    [/daytime|day time|daylight|days/g,'day'],
    [/including (?:both )?(?:night and day|day and night)(?: orders)?/g,' '],
    [/prior to/g,'before'],
    [/what city/g,'which city'],
    [/(?:list|show|order|sort) (?:the )?cities by/g,'rank cities by'],
    [/from (lowest|highest) to (?:highest|lowest)|(lowest|highest) first/g,(_,direction,order)=>direction||order],
    [/lightest|smallest/g,'lowest'],
    [/heaviest|most numerous/g,'highest'],
    [/posted|registered|saw|reported/g,'recorded'],
    [/reached (?:their|the) (?:customers?|buyers?|recipients?)/g,'arrived'],
    [/despite|along with|as well as/g,'and'],
    [/purchased/g,'ordered'],
    [/tickets/g,'orders'],
    [/returning (?:users|buyers|customers|shoppers)/g,'repeat buyers'],
    [/generate|collect/g,' '],
    [/paid (?:a )?rs (15|25) (?:in )?(?:delivery )?(?:fee|fees|charge)/g,'fee$1'],
    [/(?:at or above|at or over)/g,'ge'],
    [/(?:at or below|at or under)/g,'le'],
    [/(\d+) minutes? or (?:less|fewer)/g,'le $1 minutes'],
    [/(\d+) minutes? or more/g,'ge $1 minutes'],
    [/priced at (?!least|most)/g,'worth '],
    [/(?:largest|biggest|highest|greatest) (day |night )?(?:total )?loss(?:es)? per order/g,'lowest $1unit'],
    [/(?:largest|biggest|highest|greatest) (day |night )?(?:total )?loss(?:es)?/g,'lowest $1total margin'],
    [/(\d+)(?:st|nd|rd|th)? percentile|percentile (\d+)|p ?(\d+)|median|lower quartile|upper quartile/g,
      (x,a,b,c)=>'quant'+(a||b||c||({'lower quartile':25,'upper quartile':75}[x]||50))],
    [/quant(\d+) (?:of )?(?:the )?(?:amount spent|spend|gmv|amount paid) per (?:order|purchase|transaction|basket)/g,'quant$1'],
    [/quant(\d+) (?:of )?(?:the )?(?:gross )?(?:the )?(?:(day|night) )?(?:order|basket|ticket|transaction|purchase|checkout)(?: (?:value|amount|price|size)s?)?/g,'quant$1 $2'],
    [/quant(\d+) (?:of )?(?:the )?(?:(day|night) )?(?:gmv|spend) per (?:purchase|transaction|order|basket)/g,'quant$1 $2'],
    [/(?:order|basket|ticket|transaction|purchase) (?:value|size|amount)s? (?:at (?:the )?)?quant(\d+)/g,'quant$1'],
    [/(?:basket|ticket|purchase|transaction|order)(?: (?:size|amount|value))? on average/g,'aov'],
    [/(?:average|avg|mean|typical average) (day |night )?(?:basket|ticket|purchase|transaction|checkout)(?: (?:size|amount|value|price))?(?!s\b)/g,'$1aov'],
    [/(?:average|mean|avg) (?:amount )?(?:spent|spend|paid) (?:on each|per) (day |night )?(?:basket|purchase|transaction|order)/g,'$1aov'],
    [/average value of (day |night )?(?:purchases|baskets|orders)/g,'$1aov'],
    [/topped|led on/g,'had the highest'],
    [/order values? (?:of )?(?=at least|at most|below|over|under|above|greater|more|less)/g,'orders worth '],
    [/worth (?:a minimum of|no fewer than)/g,'worth ge'],
    [/worth a maximum of/g,'worth le'],
    [/priced|costing|valued at/g,'worth'],
    [/worth rs (\d+) (?:or above|or higher|or more|and up)/g,'worth ge rs $1'],
    [/worth rs (\d+) (?:or below|or lower|or less)/g,'worth le rs $1'],
    [/non zero (?:delivery )?(?:fee|charge)/g,'paidfee'],
    [/free of (?:delivery )?(?:fees?|charges?)/g,'waived'],
    [/all four cities|all 4 cities/g,'all cities'],
    [/(?:average|mean|avg) (day|night) (?:order|basket|transaction|ticket) (?:value|size|amount)/g,'$1 aov'],
    [/(?:average|mean) number of orders per (?:active )?(?:buyer|customer|shopper)/g,'frequency'],
    [/gmv (?:was |is )?refunded as (?:a )?(?:percentage|percent|fraction|share)/g,'refundrate'],
    [/delay|delays|late arrival/g,'late'],
    [/how many (?:of the )?(?:night|day) stores/g,'storecount'],
    [/tally (?:up )?(?:the )?(?:of )?(?=(?:(?:night|day|late|refunded|overnight|control|treatment) )*(?:orders|purchases|transactions|deliveries|checkouts)\b)/g,'count '],
    [/order volume|order count|volume of orders|total number of orders/g,'orders'],
    [/completed deliveries|fulfilled deliveries/g,'orders'],
    [/week number|week no\./g,'week'],
    [/by experiment group|by arm/g,'by group'],
    [/bangalore|bombay|gurgaon|hyd/g, x=>({bangalore:'bengaluru',bombay:'mumbai',gurgaon:'gurugram',hyd:'hyderabad'})[x]],
    [/deliveries|purchases|transactions|baskets|checkouts|shipments/g,'orders'],
    [/first (?:ever )?(?:purchase|order)/g,'firstpurchase'],
    [/total gross sales|total sales|gross order value|(?:total )?value of (?:all )?orders|total order value|gross spend/g,'gmv'],
    [/orders per (?:assigned )?(?:users?|customers?)/g,'perassigned'],
    [/(?:assigned (?:users?|customers?|buyers?)|(?:users?|customers?|buyers?|shoppers?|people) (?:were |are )?assigned|(?:users?|customers?|shoppers?) (?:were |are )?in (?:the )?(?=control|treatment|free delivery|experiment))/g,'assigned '],
    [/(?:free delivery|treatment) (?:buyers|users|customers)/g,'treatment buyers'],
    [/control (?:buyers|users|customers)/g,'control buyers'],
    [/first week of night delivery/g,'week 9'],
    [/gmv per (night|day) order/g,'aov $1'],
    [/customers?|people|shoppers?|users?|purchasers?|buyers?/g,'buyers'],
    [/treatment(?: group| arm)?|free delivery (?:group|arm|cohort|users)|waiver (?:group|arm)|test (?:group|arm)/g,'treatment'],
    [/control(?: arm| cohort| group)?|paid (?:arm|group)/g,'control'],
    [/pre launch|before (?:the )?launch/g,'prelaunch'],
    [/since (?:the )?launch|post launch|after (?:the )?launch/g,'postlaunch'],
    [/last week|final week|latest week|most recent week/g,'week 16'],
    [/first (?:launch )?week/g,'week 9'],
    [/orders? (?:with|having|had) (?:an? )?(?:gmv|order value|basket value)(?= (?:above|below|under|over|exceeding|at |greater|less|more|worth|gt|lt|le|ge))/g,'orders worth'],
    [/average (?:order|basket|ticket|purchase|transaction) (?:size|value|amount)|mean (?:order|basket|ticket|purchase|transaction) (?:value|size|amount)|average check|avg order value|average spend per order|gmv per order/g,'aov'],
    [/(?:with|having|had) (?:an? )?(?:gmv|order value|basket value)(?= (?:above|below|under|over|exceeding|at |greater|less|more|worth|gt|lt|le|ge))/g,'worth'],
    [/exceeded(?= rs \d)/g,'gt'],
    [/average value per order|mean spend per order|average amount per order|mean value per order|average value of an order|avg basket size/g,'aov'],
    [/gross merchandise (?:value|volume)|gross gmv|gross sales|total basket value/g,'gmv'],
    [/gmv (?:net of|less|minus|after(?: subtracting| deducting| removing| accounting for)?|excluding) (?:all )?refunds?|net sales|net gmv/g,'netgmv'],
    [/contribution margin|contribution|profit/g,'margin'],
    [/per (?:delivery|purchase|transaction|basket)|for each order/g,'per order'],
    [/(?:rate|percentage|share|fraction|proportion) of (?:repeat|returning) (?:active )?buyers|(?:repeat|returning) buyers (?:percentage|rate)/g,'repeatrate'],
    [/repeat (day|night) buyers/g,'$1 repeat buyers'],
    [/repeat (day|night) orders/g,'$1 subsequent'],
    [/repeat (?:purchase |buyer |customer |order )?(?:rate|percentage)|repurchase rate/g,'repeatrate'],
    [/refund (?:rate|percentage)|refunded gmv as a percentage of gmv/g,'refundrate'],
    [/refund amount|amount refunded|total refunds|refunded gmv|refund value/g,'refundsum'],
    [/total (?:delivery )?fee collected|fees collected/g,'fees'],
    [/total (?:amount of )?discounts?(?! (?:orders|deliveries))|discount amount/g,'discounttotal'],
    [/average delivery (?:duration|time)|mean delivery (?:time|duration)/g,'avgtime'],
    [/no later than promised|arrived as promised|within the (?:agreed time|delivery window)|on or before (?:the |their )?(?:promised time|deadline)|on schedule/g,'ontime'],
    [/took longer than promised|overdue|ran late|missed their eta|failed the sla|too late|outside the promised window/g,'late'],
    [/before (?:the |their )?eta|beat (?:the |their )?(?:deadline|eta)/g,'early'],
    [/(?:missed|breached|exceeded|overshot|failed to meet|broke) (?:the |their |its |our )?(?:(?:agreed|promised|delivery|service) )*(?:promise|deadline|window|target|sla|eta|time)|(?:past|after|beyond) (?:their |the )?(?:promised |agreed )?(?:deadline|time|window|eta)|later than promised|delayed|behind schedule|tardy/g,'late'],
    [/(?:on time|by (?:the |their )?(?:promised time|deadline)|within (?:their |the )?(?:delivery )?(?:promise|promised time|promised minutes|deadline|sla))|(?:met|kept|hit) (?:the |their )?(?:promised |delivery |agreed )?(?:time|promise|deadline|sla)|punctual/g,'ontime'],
    [/before (?:the |their )?(?:deadline|promised time)|earlier than promised|ahead of schedule/g,'early'],
    [/(?:full|complete) refunds?|fully refunded|refunded in full/g,'fullrefund'],
    [/exactly (?:on|at) (?:the |their )?(?:promised (?:minute|time)|promise|deadline)/g,'exactpromise'],
    [/neither fully nor partially refunded|neither partially nor fully refunded/g,'not refunded'],
    [/partial refunds?|partially refunded|refunded in part/g,'partialrefund'],
    [/money was returned|payment back|money refunded|refund issued|refund processed|payment refunded/g,'refunded'],
    [/price reduction|money off|reduced prices|discount applied|discounted prices|below full price/g,'discounted'],
    [/money back|money returned|reimbursed|reimbursements?|refunds?/g,'refunded'],
    [/markdowns?|discounts?|price cuts?|reduced price/g,'discounted'],
    [/(?:zero|0|no|waived|without a) (?:delivery )?(?:fee|charge)|delivery fee (?:of |was )?(?:0|zero|waived)|fee waived|free delivery/g,'waived'],
    [/(?:actually )?(?:charged|incurred) (?:a |the )?delivery fee(?! (?:of|rs|\d))/g,'paidfee'],
    [/paid (?:a |the )?delivery fee|non zero delivery fee/g,'paidfee'],
    [/no more than|at most|not more than|up to|no longer than|within/g,'le'],
    [/at least|no less than|not less than/g,'ge'],
    [/(?:strictly )?(?:higher than|more than|greater than|longer than|above|over|exceeding|in excess of)/g,'gt'],
    [/(?:strictly )?(?:lower than|less than|shorter than|below|under|fewer than)/g,'lt'],
    [/exactly|equal to/g,'eq'],
    [/percent(?:age)?|share|fraction|proportion|portion|pct/g,'percent'],
    [/other than|apart from|excluding|except|not in|not from|everywhere but/g,'outside'],
    [/all (?:the )?16 weeks|entire (?:period|dataset)|full 16 weeks/g,'fullperiod'],
    [/most|maximum|greatest|largest|biggest|highest|top/g,'highest'],
    [/least|minimum|fewest|smallest|lowest|bottom/g,'lowest']
  ];
  function normalize(input){
    let s=input.toLowerCase().replace(/\b(?:weren|wasn|didn|hadn|aren|isn)['’]t\b/g,'not')
      .replace(/\b(?:over|across) (?:the )?(?=(?:last|previous|past|final|first|latest) |weeks? )/g,'during ')
      .replace(/\b(?:before|after) (?=(?:10|15|ten|fifteen) min)/g,x=>x==='before '?'lt ':'gt ').replace(/[’']s\b/g,'').replace(/(\d),(\d{3})/g,'$1$2')
      .replace(/(\d)\s*[-–]\s*(\d)/g,'$1 to $2').replace(/[-–]/g,' ')
      .replace(/≥|>=/g,' ge ').replace(/≤|<=/g,' le ').replace(/>/g,' gt ').replace(/</g,' lt ')
      .replace(/%/g,' percent ').replace(/₹|rs\.?\s*(?=\d)|\binr\b/g,' rs ')
      .replace(/\bw(?:k)?\s*#?(\d+)\b/g,'week $1').replace(/(\d)(min)/g,'$1 $2')
      .replace(/[?!.]+$/g,'').replace(/[,;:]/g,' ').replace(/\s+/g,' ').trim();
    s=s.replace(/\b(first|last) (\w+) launch weeks?\b/g,'$1 $2 weeks')
      .replace(/\b(last|past|first|latest|previous|final) (?!during |in |for |across |over )(\w+) weeks?\b/g,(_,t,n)=>{
      const count=Number(n)||numbers.indexOf(n);
      if(count<1||count>16||t==='first'&&count>8)reject('Specify the dataset weeks, from 1 to 16.');
      return t==='first'?'weeks 9 to '+(8+count):'weeks '+(17-count)+' to 16';
    });
    s=s.replace(/\b(?:week|weeks|in|and|through|to|over|under|than|within|least|exactly) (?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen)\b/g,x=>x.split(' ')[0]+' '+numbers.indexOf(x.split(' ')[1]));
    s=s.replace(/\b(ten|fifteen)(?= min)/g,x=>String(numbers.indexOf(x)))
      .replace(/\brs (\d+) (?:or (less|more|lower|higher)|and (above|below))\b(?! (?:than|rs|\d))/g,(_,v,a,b)=>['more','higher','above'].includes(a||b)?'ge rs '+v:'le rs '+v)
      .replace(/\bbetween weeks? (\d+) and (?:week )?(\d+)\b/g,
         /\b(?:compare|difference|gap|versus|compared)\b/.test(input.toLowerCase())?'week $1 and week $2':'weeks $1 to $2')
      .replace(/\b(week[s]? \d+) (?:through|to|until) week (\d+)\b/g,'$1 to $2');
    for(const m of s.matchAll(/\b(?:between |outside )?(?:rs )?(\d+) (?:and |to )rs (\d+)\b/g)){
      if(+m[1]>+m[2]&&/^(between |outside )| to /.test(m[0]))reject('Give the lower basket bound first.');
    }
    // Strip conversational framing only at the sentence boundary.
    s=s.replace(/^(?:hey |hi |please )*(?:(?:could|can|would) you (?:please )?)?(?:tell me |show me |work out |help me find |figure out |find out |check |give me )(?=what |which |how |the |whether )/,'')
      .replace(/\b(?:average ticket size|average spend per checkout|average cart value|mean basket spend)\b/g,'aov')
      .replace(/\b(?:in comparison with|when compared with|stacked against)\b/g,'versus')
      .replace(/\b(?:more expensive|pricier) (night |day )?(?:baskets|orders) on average\b/g,'higher $1aov')
      .replace(/\b(?:came back|returned) for (?:a |another )?second (?:purchase|order)\b/g,'made at least two orders');
    // Bind statistical modifiers before mapping their underlying nouns.
    s=s.replace(/\b(?:precisely|exactly on the dot)\b/g,'exactly')
      .replace(/\b(?:how large|how big|how small)\b/g,'what')
      .replace(/\b(average|mean|avg) gross (?:spend|amount spent) per (day |night )?order\b/g,'$2aov')
      .replace(/\b(average|mean|avg) (night|day) delivery (?:minutes|time|duration)(?: in minutes)?\b/g,'$2 avgtime')
      .replace(/\b(?:average|mean|avg) time to deliver\b/g,'avgtime')
      .replace(/\btime to deliver\b/g,'delivery time')
      .replace(/\b(?:transaction|purchase|delivery|checkout) (?:total|count)\b/g,'order count')
      .replace(/\b(?:totaled|totalled|amounted to)\b/g,'cost')
      .replace(/\b(?:getting|receiving)\b/g,'received')
      .replace(/\bgmv (?:remaining|remained|left) after\b/g,'gmv after')
      .replace(/\bafter (?:the|its|their) promise\b/g,'late')
      .replace(/\bexactly on time\b/g,'exactpromise')
      .replace(/\b(median|p\d+|\d+th percentile) (?:of |for )?gmv per (night |day )?order\b/g,'$1 $2order value')
      .replace(/\b(p\d+|median|\d+th percentile) for\b/g,'$1 of')
      .replace(/\b(?:outside|not between) rs (\d+) (?:and|to) rs (\d+)\b/g,'( lt rs $1 or gt rs $2 )')
      .replace(/\brs (\d+) to rs (\d+)(?: inclusive)?\b/g,'( ge rs $1 and le rs $2 )');
    if(/\b(?:buyers?|customers?|people|shoppers?|users?)\b/.test(s)){
      s=s.replace(/\bjust (?=one |two |three |\d)/g,'exactly ')
        .replace(/\b(once|twice|thrice) or (more|fewer|less)\b/g,(_,n,op)=>(op==='more'?'ge ':'le ')+({once:1,twice:2,thrice:3})[n]+' times')
        .replace(/\b(once|twice|thrice)\b/g,(_,x)=>({once:1,twice:2,thrice:3})[x]+' times')
        .replace(/\b[a-z]+(?= (?:or more |or fewer |or less )?(?:(?:day|night|overnight) )?(?:orders?|purchases?|deliveries|times)\b)/g,
          x=>numbers.includes(x)?String(numbers.indexOf(x)):x)
        .replace(/\b(\d+) (?:or more|or fewer|or less) (?=(?:(?:night|day|overnight) )?(?:orders|times|purchases|deliveries))/g,
          (x,n)=>(x.includes('more')?'ge ':'le ')+n+' ');
    }
    s=s.replace(/\b(?:gross )?(?:bill|cart|basket|ticket|purchase|order) (?:amount |value |total )?(?:of |was )?(?=(?:at least|at most|above|below|over|under|less than|more than|between|exactly) (?:rs|\d))/g,
      (x,i,str)=>/\b(?:orders|deliveries|purchases)\b/.test(str.slice(0,i))?'worth ':'orders worth ')
      .replace(/\bwhich (?:experiment )?arm\b/g,'which group')
      .replace(/\bspent (more|less) per (?:order|purchase|transaction)\b/g,(_,d)=>'had the '+(d==='more'?'higher':'lower')+' aov');
    // Resolve comparisons between named groups before mapping a fee waiver
    // to an observed order outcome. The assignment and the fee are distinct.
    if(/\bcontrol\b/.test(s)&&/\b(?:or|vs|versus|compare|compared|than|between)\b/.test(s))
      s=s.replace(/\bfree delivery\b/g,'treatment');
    s=s.replace(/\b(?:basket|ticket|cart|bill|purchase|checkout|transaction)(?: (?:size|price|amount|value|total))? (?:worth|costing|priced at|valued at)\b/g,'worth')
      .replace(/\b(?:average|mean|avg) (night |day )?(?:bill|cart|spend per order)(?: (?:size|value|total))?\b/g,'$1aov')
      .replace(/\b(?:at most|no more than|below|under|above|over|between|most|than) (\w+)\b/g,(x,n)=>numbers.indexOf(n)>0?x.slice(0,-n.length)+numbers.indexOf(n):x)
      .replace(/\b(?:excluding|except|outside) both\b/g,'outside')
      .replace(/\b(?:excluding|except|outside) (?:the )?cities of\b/g,'outside');
    for(const [pattern,replacement] of words)s=s.replace(new RegExp('\\b(?:'+pattern.source+')\\b','g'),replacement);
    s=s.replace(/\b(larger|bigger|higher|greater|smaller|lower|more|fewer) (?:for |in |among |during |at )?(control|treatment|night|day|bengaluru|hyderabad|mumbai|gurugram|week \d+) or (?:for |in |among |during |at )?(control|treatment|night|day|bengaluru|hyderabad|mumbai|gurugram|week \d+)\b/g,'$2 versus $3')
      .replace(/\b(?:which|what) (?:group|arm|city|period) (?:had|saw|recorded) (?:the )?(?:higher|larger|lower|smaller) (.+?) (control|treatment|night|day|bengaluru|hyderabad|mumbai|gurugram) or (control|treatment|night|day|bengaluru|hyderabad|mumbai|gurugram)\b/g,'$1 $2 versus $3');
    // A redundant unit describes the same rate. Never drop a different
    // denominator such as net GMV or order count.
    if(/\brefundrate\b/.test(s))s=s.replace(/\bas (?:a )?(?:percent|share|fraction) of gmv\b/g,' ');
    s=s.replace(/\bpercent of (night|day) gmv (?:was |is )?refunded\b/g,'$1 refundrate')
      // A relative clause qualifies the reference population if another
      // outcome follows. Only lift it to the numerator for a terminal clause.
      .replace(/\bpercent of ((?:night |day )?orders) that (?:were|are|arrived|had) (ontime|late|refunded|discounted|early)\b(?!.*\b(?:were|are|had|have|arrived|received|came|cost|took|got|did|missed|originated|occurred|happened|qualified)\b)/g,'percent of $1 were $2')
      .replace(/\b(?:were|are) there (?:more|fewer) (.*?) (?:for|in|among) (control|treatment) or (control|treatment)\b/g,'$1 $2 versus $3')
      .replace(/\b(different|distinct|unique) (night|day) buyers\b/g,'$2 buyers');
    s=bindComparison(s);
    const rankingQuestion=/\bwhich (?:group|city|week|period)\b/.test(s);
    if(rankingQuestion&&!/\b(?:versus|vs|than)\b/.test(s)){
      s=s.replace(/\b(?:higher|larger|bigger|greater|more)\b/g,'highest')
        .replace(/\b(?:lower|smaller|fewer)\b/g,'lowest')
        .replace(/\b(control|treatment) or (control|treatment)\b/g,'$1 and $2');
    }
    // For statistics on orders an arm-qualified person is a filter. Preserve
    // the person noun for counts, conversion, repeat and distinct histories.
    if(/\b(?:quant\d+|avgtime|aov|netgmv|gmv|refundrate|margin|revenue)\b/.test(s)
       &&!/\b(?:per|distinct|unique|active|repeat|only|cohort)\b/.test(s))
      s=s.replace(/\b(control|treatment) buyers\b/g,'$1');
    return s.replace(/\bworth rs (\d+)\b(?!\s*(?:to|or|and|[.]))/g,'worth eq rs $1')
      .replace(/\boutside (?:the )?(treatment|control)\b/g,(_,a)=>a==='control'?'treatment':'control')
      .replace(/\b(?:yet|but) not both\b/g,'xorend').replace(/\b(?:yet|but)\b/g,'and')
      .replace(/\bcosting\b/g,'worth')
      .replace(/\b(?:did not|didn't|never|without|no)\b/g,'not')
      .replace(/\b(unrefunded|undiscounted)\b/g,'not $1').replace(/\bun(refunded|discounted)\b/g,'$1')
      .replace(/\bneither\b/g,'not').replace(/\bnor\b/g,'and not')
      .replace(/\b(?:wk|wks)\b/g,'week').replace(/\s+/g,' ').trim();
  }

  // A row is one disjoint outcome cell. Negation and OR operate on the
  // same cell before summation, so no independence assumption is needed.
  const flags={
    exactpromise:x=>x[5]===0,late:x=>x[5]>0,early:x=>x[5]<0,ontime:x=>x[5]<=0,refunded:x=>x[7]>0,
    fullrefund:x=>x[7]===2,partialrefund:x=>x[7]===1,discounted:x=>!!x[6],
    waived:x=>x[8]===0,paidfee:x=>x[8]>0,fee15:x=>x[8]===15,fee25:x=>x[8]===25
  };
  const compare=(op,a,b)=>({lt:a<b,gt:a>b,le:a<=b,ge:a>=b,eq:a===b})[op];
  function expression(tokens,atoms=[]){
    if(!tokens.length)return ()=>true;
    let i=0;
    function term(){
      let t=tokens[i++];
      if(t==='not'){const p=term();return x=>!p(x);}
      if(t==='('){const p=group();if(tokens[i++]!==')')reject('Check the closing parenthesis.');return p;}
      if(atoms.length&&t?.startsWith('#')){
        const [op,k]=atoms[Number(t.slice(1))];
        return x=>compare(op,x,k);
      }
      if(Object.hasOwn(flags,t))return flags[t];
      let match=/^(lt|gt|le|ge|eq)(10|15)$/.exec(t);
      if(match)return x=>compare(match[1],x[4],match[2]==10?1:3);
      reject('Name an outcome after each operator.');
    }
    function group(){
      let p=term(),op;
      while(i<tokens.length&&tokens[i]!==')'){
        const next=['or','and','xor'].includes(tokens[i])?tokens[i++]:'and';
        if(op&&op!==next)reject('Group mixed AND and OR with parentheses.');
        op=next;
        const prev=p,q=term();
        p=next==='and'?x=>prev(x)&&q(x):next==='or'?x=>prev(x)||q(x):x=>prev(x)!==q(x);
      }
      return p;
    }
    let test=group();
    if(i!==tokens.length)reject('Check the condition grouping.');
    return test;
  }
  const ignored=new Set(('what how many much which where was were are is be been being did do does a an the of to during for from in across between through since at on by with had have has get got receive received that who whose came come originated originate occurred happened placed made delivered deliver arrived arrive recorded record logged processed completed fulfilled took taking take their them it arriving arrival make generated among earn they its we us our please give me show tell can you could would find report calculate give list return display provide get want know see check pull sum count counts number total volume value worth cost priced price amount rs rupees both either any all also there here place placement still charged out per each together combined order orders ordered ordering shopped buy bought purchase delivery bookings just group arm dataset experiment specifically overall entire period network networkwide time launch after').split(' '));
  function scope(s){
    const omitted=[];
    s=s.replace(/\boutside (?:the )?(?:cities of )?((?:bengaluru|mumbai|gurugram|hyderabad)(?: (?:(?:and|or) )?(?:bengaluru|mumbai|gurugram|hyderabad))*)\b/g,(_,list)=>{
      omitted.push(...list.split(' ').filter(c=>cities.includes(c)).map(c=>cities.indexOf(c)));
      return ' ';
    });
    const pooled=/\bcombined\b/.test(s)||/\b(?:bengaluru|mumbai|gurugram|hyderabad) or (?:bengaluru|mumbai|gurugram|hyderabad)\b/.test(s);
    if(pooled)s=s.replace(/\b(bengaluru|mumbai|gurugram|hyderabad) (?:or|and) (?=bengaluru|mumbai|gurugram|hyderabad)/g,'$1 ');
    const f={pooled,cities:[],periods:[],arms:[],weeks:[],exclude:unique(omitted),tokens:[],targets:[]};
    const take=(re,fn)=>{s=s.replace(re,(...m)=>{fn(...m);return ' ';});};
    take(/\b(?:between|from) (\d+) (am|pm) (?:and|to) (\d+) (am|pm)\b/g,(_,l,a,h,b)=>{
      const hour=(v,ap)=>v%12+(ap==='pm'?12:0);
      f.hours=[hour(l,a),hour(h,b)||24];
      if(l>12||h>12||l<1||h<1||f.hours[0]===f.hours[1])reject('Use two different whole hours from 1 to 12 with AM or PM.');
    });
    take(/\boutside (bengaluru|mumbai|gurugram|hyderabad)\b/g,(_,c)=>f.exclude.push(cities.indexOf(c)));
    take(/\b(after|before|since|through|until) week (\d+)\b/g,(_,word,num)=>{
      const n=Number(num);
      if(n<1||n>16)reject('Choose a week from 1 through 16.');
      if(word==='before')f.weeks.push([n>9?9:1,n-1]);
      else if(word==='after'||word==='since')f.weeks.push([n+Number(word==='after'),16]);
      else f.weeks.push([n<9?1:9,n]);
    });
    take(/\b(?:weeks? )?(\d+) (?:through|to|until) (?:week )?(\d+)\b/g,(_,l,h)=>f.weeks.push([+l,+h]));
    take(/\b(?:both )?weeks? (\d+) and (?:week )?(\d+)\b/g,(_,l,h)=>f.weeks.push([+l,+l],[+h,+h]));
    take(/\bweek[s]? (\d+)\b/g,(_,w)=>f.weeks.push([+w,+w]));
    take(/\b(prelaunch|fullperiod)\b/g,(_,w)=>f.weeks.push([1,w==='prelaunch'?8:16]));
    if(/\bpostlaunch\b/.test(s)&&f.weeks.some(a=>a[0]<9))reject('Choose a single launch window.');
    s=s.replace(/\bpostlaunch\b/g,' ');
    take(/\b(bengaluru|mumbai|gurugram|hyderabad)\b/g,(_,c)=>f.cities.push(cities.indexOf(c)));
    take(/\b(night|day)\b/g,(_,b)=>f.periods.push(period.indexOf(b)));
    take(/\b(control|treatment)\b/g,(_,b)=>f.arms.push(+(b==='treatment')));
    if(f.weeks.some(([lo,hi])=>lo<1||hi>16||hi<lo))reject('Use weeks 1–16, with the earlier week first.');
    s=s.replace(/\b(?:delivery )?(?:fee|charge) (?:of |was )?(?:rs )?(15|25)\b/g,'fee$1')
      .replace(/\b(?:rs )?(15|25) (?:delivery )?(?:fee|charge)\b/g,'fee$1')
      .replace(/\b(?:after )?(lt|le|gt|ge|eq) (10|15) min(?:ute)?s?\b/g,'$1$2');
    take(/\b(lt|le|gt|ge|eq) (?:rs )?(\d+)\b/g,(_,op,v)=>f.targets.push([op,+v]));
    if(/\b(?:not|or|and)\s*$/.test(s.trim())&&/\b(?:late|early|refunded|discounted|ontime)\b/.test(s))reject('Complete the second condition.');
    // "with either A or B" binds the pair as a unit under the
    // preceding condition. An unmarked mixed AND/OR remains ambiguous.
    s=s.replace(/\beither (?:a )?(\w+) or (?:a )?(\w+)\b(?! xorend)/g,
      (phrase,l,r)=>Object.hasOwn(flags,l)&&Object.hasOwn(flags,r)?' ('+l+' or '+r+') ':phrase);
    const tokens=s.replace(/([()])/g,' $1 ').trim().split(/\s+/).filter(t=>t&&!ignored.has(t));
    if(tokens.includes('xorend')){
      if(tokens.filter(t=>t==='or').length!==1)reject('Use two alternatives for exclusive OR.');
      tokens[tokens.indexOf('or')]='xor';tokens.splice(tokens.indexOf('xorend'),1);
    }
    // Remove conjunctions between dimension labels, never unknown restrictions.
    while(tokens[0]==='and')tokens.shift();
    while(tokens.at(-1)==='and')tokens.pop();
    for(const t of tokens)if(!Object.hasOwn(flags,t)&&!/^(?:lt|gt|le|ge|eq)(?:10|15)$/.test(t)&&!['and','or','not','xor','(',')'].includes(t))
      reject('Could not place “'+t+'”. Try one measure and include city, period and week.');
    f.tokens=tokens;
    f.predicate=expression(tokens);
    return f;
  }

  const metricNames={quantile:"Order value",subsequent:'Orders after the first',repeatvolume:'Orders from repeat buyers',assigned:'Assigned users',perassigned:'Orders per assigned user',orders:'Delivered orders',gmv:'GMV',netgmv:'Net GMV',aov:'Average order value',
    margin:'Total contribution',unit:'Contribution per order',refundsum:'Refunded GMV',
    refundrate:'Refunded GMV / GMV',buyers:'Distinct buyers',repeat:'Repeat buyers',repeatrate:'Repeat rate',
    avgtime:'Mean delivery minutes',shared:'Buyers in both weeks',percent:'Order share',
    discounts:'Total discounts',fees:'Delivery fees',revenue:'Net revenue',frequency:'Orders per buyer',buyerspend:'Gross GMV per active buyer',netbuyerspend:'Net GMV per active buyer'};
  // Resolve additive measures against an explicit population. Division occurs
  // inside each group before sorting or taking differences, never on row means.
  const unitMeasures={revenue:'Net revenue',refundsum:'Refunded GMV',fees:'Delivery fees'};
  for(const [source,name] of Object.entries(unitMeasures))
    for(const base of ['orders','buyers'])
      metricNames[source+'By'+base]=name+' per '+(base==='orders'?'order':'active buyer');
  function compile(input){
    let s=normalize(input);
    const unit=/\b(?:(?:average|mean) )?(?:net (?=revenue)|delivery (?=fees))?(revenue|refundsum|fees) (?:per|for each|on each) (day |night )?((?:delivered )?order|active buyers|buyers)\b/g;
    const ratios=[...s.matchAll(unit)];
    if(ratios.length){
      if(ratios.length!==1)reject('Choose one financial measure and denominator.');
      const [phrase,source,band,denominator]=ratios[0];
      const base=denominator.endsWith('order')?'orders':'buyers';
      const inner=compile(s.replace(phrase,(band||'')+source));
      if(inner.metric!==source||inner.part||inner.root.tokens.length||inner.root.targets.length||inner.root.hours)
        reject('Use city, week, period or group filters for financial ratios.');
      return {...inner,metric:source+'By'+base,division:{source,base}};
    }
    // Resolve subject, denominator and qualifiers while the noun phrases
    // are intact. Buyers naming the experiment arm are not a distinct count.
    s=s.replace(/\b(?:by|from|among|for) assigned (?:to |in )?(?:the )?(control|treatment)\b/g,'by $1')
      .replace(/\boutside (?:those |orders )?(?:from|in) /g,'outside ')
      .replace(/\b(?:by|from|for|among) (?:the )?buyers (?:assigned )?(?:in|to|from) (?:the )?(treatment|control)\b/g,'by $1')
      .replace(/\bpercent of (day |night )?buyers (?:were|are) repeat buyers\b/g,'$1repeatrate')
      .replace(/\b(?:order )?frequency per (?:active )?buyers\b/g,'frequency')
      .replace(/\b(?:average|mean) (day |night )?margin per order\b/g,'$1unit')
      .replace(/\bpercent of (late|refunded|discounted|ontime|early) (day|night) orders(.*?) among (?:its |their |all )?\2 orders\b/g,'percent of $2 orders$3 were $1')
      .replace(/\b(weeks? \d+ and (?:week )?\d+)(.*?) both weeks$/,'$1$2');
    if(/\b(?:count|how many|number of) (?:(?!buyers\b)\w+ ){0,4}orders\b/.test(s)
       && /\bbuyers\b/.test(s)&&!/\b(?:repeat buyers|per (?:active )?buyers|(?:control|treatment) buyers)\b/.test(s))
       reject('Specify the orders to count separately from the buyer cohort.');
    const quant=s.match(/\bquant\d+\b/g)||[];
    if(quant.length){
      if(quant.length!==1||!/\b(?:basket|order|ticket|purchase|transaction|checkout|gmv|spend)s?\b/i.test(input)
        ||/\b(?:minutes?|time|delivery time|margin|discount|fees?|refunds?|buyers|customers|per user)\b/.test(s))
        reject('Choose one percentile of individual order values.');
      s=s.replace(quant[0],'quantile');
    }
    if(/\b(?:on average|average|avg) aov\b/.test(s))s=s.replace(/\b(?:on average|average|avg) aov\b/g,'aov');
    if(/\b(?:only|just) (?:day|night) buyers\b/.test(s))reject('Ask Streamlit about buyers exclusive to a period.');
    if(/\b(?:sundays?|mondays?|weekends?|cancelled|test orders|food|coupon|rider|only|firstpurchase)\b/.test(s))reject('Those filters need another data source or the full Streamlit workspace.');
    if(/\b(?:day|night) orders (?:were |are )?after refunds\b/.test(s)&&!/\bnetgmv\b/.test(s))reject('For refund-adjusted money ask for net GMV.');
    if(/\b(?:rs|cost|priced|worth) (?:-|minus)\d+/.test(input.toLowerCase())||/[₹]\s*-\d/.test(input))reject('Use positive GMV thresholds.');
    if(!s||s.length>360||/[^\w ().]/.test(s))reject('Use a single question with city, week and metric.');
    // An arm noun can modify a purchase or be the population being counted.
    // Resolve the governing measure before removing either noun.
    s=s.replace(/\b(?:unique|distinct|active|different) (day|night) buyers\b/g,'$1 buyers')
      .replace(/\bbuyers (?:who |that )?(?:were |are )?active\b/g,'buyers')
      .replace(/\band again (?:in )?week\b/g,'and week')
      .replace(/\b(?:for which |with |having )?gmv (?:was |is |of )?(?=(?:gt|ge|le|lt|eq) )/g,'worth ')
      .replace(/\b(?:over|gt) the weeks\b/g,'during weeks')
      .replace(/\b(?:were|are) active\b/g,'');
    if(/\bweekly\b/.test(s))s=s.replace(/\bweekly\b/g,/\bweek \d+\b/.test(s)?'':'by week');
    if(/\b(?:orders|aov|netgmv|gmv|margin|unit|refundrate|avgtime|repeatrate)\b/.test(s)&&
       !/\b(?:how many|number of|count) (?:unique |distinct |active )?(?:control|treatment) buyers\b/.test(s))
      s=s.replace(/\b(control|treatment) buyers\b/g,'$1');
    // Preserve the subject of the reference clause before extracting filters.
    s=s.replace(/^(?:out of|among|of) (.+?) (?:what|which) percent (?:of (.+? orders?) )?(.+)$/,
      (_,prefix,noun,tail)=>'percent of '+prefix+' '+(noun||'')+' '+tail)
      .replace(/\b(?:how many|the number of|count of|number of)\b/g,'count')
      .replace(/\b(?:total |sum of )discounted(?: amount)?\b(?! orders?\b)/g,'discounts')
      .replace(/\b(?:total )?delivery fees\b/g,'fees').replace(/\bnet revenue\b/g,'revenue')
      .replace(/\b(?:orders per buyers|orders per active buyers)\b/g,'frequency')
      .replace(/\brepeat buyers\b/g,'repeat').replace(/\b(?:unique|distinct|different|active) buyers\b/g,'buyers')
      .replace(/\bmargin per (night |day )?order\b/g,'unit $1')
      .replace(/\b(?:average|mean) (night |day )?margin\b/g,'unit $1')
      .replace(/\b(?:day|night) orders? (?:during|at|in) the (?:same )?period\b/g,x=>x.split(' ')[0]+' orders')
      .replace(/\b(?:arrived|delivered|took) after (10|15) minutes\b/g,'gt $1 minutes')
      .replace(/\b(ontime|late|discounted|refunded) (?:rate|percent)\b/g,'percent $1')
      .replace(/\bpercent(?: of)? gmv (?:was |is )?refunded\b/g,'refundrate')
      .replace(/\bof (?:the )?orders? that (?:were |had |got |received |arrived )?/g,'of orders that ')
      .replace(/\b(?:that|which) (?:were |had |got |received |arrived )/g,'that ')
      .replace(/\b(?:was|were|are|is) (?:delivered |placed )?(?:at |during the )?(day|night)\b/g,'were $1');
    s=s.replace(/\brepeatrate (?:of|among|for) (day |night )?buyers\b/g,'repeatrate $1')
      .replace(/\b(and|or) (?:were|are|had|received|arrived|got|came) /g,'$1 ')
      .replace(/\b(?:that|which) (?:were |had |got |received |arrived )/g,'that ');
    s=s.replace(/\b(?:the )?(?:difference|gap) (?:in|between) (?:the )?(?:number of )?/g,'difference ')
      .replace(/\b(orders?) (exceeded|exceed) rs\b/g,'$1 gt rs')
      .replace(/\b(day|night) percent of orders\b/g,'percent of orders were $1')
      .replace(/\b(orders?) (?:at|during) (?:the )?(day|night) (?:that )?(?:arrived|delivered) (late|early|ontime)\b/g,'$1 at $2 were $3')
      .replace(/\b(?:free delivery|waived) (?=assigned|group|arm)/g,'treatment ')
      .replace(/\bassigned (?:in |to )?(?:the )?waived\b/g,'assigned treatment')
      .replace(/\b(orders?) (?:cost|worth|priced) (?=gt|ge|lt|le)/g,'$1 were worth ')
      .replace(/\b(?:orders?|purchases) (?:did|from|by) (day|night) buyers\b/g,'$1 cohort');
    s=s.replace(/\b(control|treatment|bengaluru|mumbai|gurugram|hyderabad) percent of (.+)$/g,'percent of $2 came from $1');
    if(/\bper order\b/.test(s))reject('Use “margin per order” or “average order value”.');
    s=s.replace(/\b(?:by|from|did|came from) (control|treatment) buyers\b/g,'by $1')
      .replace(/\b(control|treatment) buyers (?=place\b)/g,'$1 ')
      .replace(/\borders? (?:were |are )?(?:placed )?(?:came )?(?:from|by) repeat\b/g,'repeatvolume')
      .replace(/\borders? (?:after the first|beyond the first)\b/g,'subsequent')
      .replace(/\b(?:orders?|delivery) (?:with|that had) (?:an? )?(?:gmv|order value)(?= (?:gt|lt|ge|le))/g,'orders worth')
      .replace(/\b(?:on|at) (?:the )?promised minute\b/g,'exactpromise');
    if(/\b(?:orders?|deliveries) (?:were |are )?(?:placed )?(?:came )?(?:did|by|from|for) (?:\w+ )?buyers\b/.test(s)
        ||/\bbuyers (?:that|who) (?:have )?(?:ordered|shopped|placed)\b/.test(s)&&/\bcount .*orders .*buyers/.test(s))
      reject('This is a buyer cohort, not an order filter. Open Streamlit for cohort history.');
    if(/\b(?:gmv|aov|orders?) and (?:gmv|orders?|aov|margin)\b|\btotal aov\b|\bper (?:night|day|week)\b(?! order)|\bonly (?:at |in )?(?:day|night)\b/.test(s))
      reject('Specify a single metric and period. For exclusive buyer histories use Streamlit.');
    if(!/\btotal\b/.test(s))s=s.replace(/\bmargin\b/g,'unit');
    if(/\bcount\b/.test(s)&&!/\b(?:orders?|delivery|buyers|assigned|perassigned|frequency|repeat|repeatvolume|subsequent|ordered|deliver|volume)\b/.test(s))
      reject('Specify what to count, for example “How many orders were late?”');
    s=s.replace(/\bdiscounttotal\b/g,'discounts').replace(/\bby (?:the )?experiment group\b/g,'by group')
       .replace(/\b(?:percentage|percent) of ((?:refunded|late|early|discounted|ontime) orders) at (day|night)$/,'percent of $1 were $2')
       .replace(/\b(?:more|higher|larger|greater|bigger|lower|smaller|fewer) (aov|gmv|unit|margin|orders) (?:in |for )?(\w+) or (\w+)\b/g,'$1 $2 versus $3')
       .replace(/\bby how many\b/g,'by count');
    const difference=/\b(?:difference|gap|outnumber|outnumbered|exceed|exceeded|how many (?:more|fewer)|count (?:more|fewer)|by how much|how much (?:higher|lower|more|less))\b/.test(s);
    const versus=difference||/\b(?:vs|versus|compare|compared|than)\b/.test(s);
    const ranking=/\b(lowest|highest|best|worst)\b/.exec(s)?.[1]||
      (/\brank(?:ed)?\b/.test(s)?'highest':null);
    const distribution=/\bpercent\b.*\b(?:came|come|originated) from (?:each|which) (?:city|group|week)\b/.test(s);
    const dimension=/\b(?:which|each|per|by|rank|across) (?:the )?(city|cities|week|weeks|group|period)\b(?! \d)/.exec(s)?.[1];
    if((s.match(/\b(?:by|each|which) (?:city|week|group|period)\b(?! \d)/g)||[]).length>1)reject('Select one breakdown per question.');
    if(ranking&&!dimension&&!/\bcity\b|\bcities\b/.test(s))reject('Which dimension should be ranked? Try “Which city had the lowest AOV at night?”');
    if(/\b(?:day|night) buyers\b/.test(s)&&/\b(?:gmv|netgmv|aov|unit|margin|revenue)\b/.test(s))
      reject('For buyer cohorts across periods use Streamlit. Use “night AOV” for purchases made at night.');
    if(versus)s=s.replace(/\bcompared (?:to|with)\b/g,'versus').replace(/\b(?:absolute )?(?:difference|gap|outnumber|outnumbered|exceed|exceeded|more|fewer|higher|lower|less|than|those|much|vs|versus|compare|compared|against)\b/g,' ');
    s=s.replace(/\b(?:which|each|per|by|rank|across) (?:the )?(?:city|cities|week|weeks|group|period)\b(?! \d)/g,' ')
      .replace(/\b(?:lowest|highest|best|worst|city|cities|rank|ranked)\b/g,' ').replace(/\s+/g,' ').trim();
    if(ranking)s=s.replace(/\bpercent of (late|early|ontime|discounted|refunded) ((?:day |night )?orders)\b(?!.*\b(?:came|were|are|had)\b)/g,'percent $1 of $2');
    if(/\b(?:orders?|buyers) (?:and|or) (?:aov|gmv|buyers|orders?)\b/.test(s))reject('Choose one metric.');
    const price=/\b(?:lt|le|gt|ge|eq) (?:rs )?\d+\b(?! (?:min|minute))/.test(s);
    const units=unique(s.match(/\b(?:quantile|subsequent|repeatvolume|assigned|perassigned|netgmv|gmv|aov|unit|margin|refundrate|repeatrate|refundsum|buyers|repeat|avgtime|discounts|fees|revenue|frequency|buyerspend|netbuyerspend)\b/g)||[]);
    if(units.length>1||units.length&&/\bpercent\b/.test(s))reject('Ask for one metric at a time. Use “refund rate” for refunded GMV divided by GMV.');
    const metric=units[0]||(/\bpercent\b/.test(s)?'percent':'orders');
    if(metric==='orders'&&!/\b(?:orders?|count|ordered|volume|deliver|delivery)\b/.test(s))reject('Which measure do you want? Try “How many night orders were late?”');
    if(/\b(?:orders? per|per (?:night|day|week)|count of (?:gmv|aov)|count (?:of )?(?:gmv|aov|netgmv)|\.|\d+\.\d+)\b/.test(s))
      reject('Specify one supported unit and use whole rupees for thresholds.');
    if(/\bper\b/.test(s))reject('Specify the denominator. Use orders per buyer or margin per order.');
    if(price&&!/\b(?:rs|priced|cost|worth|basket value|order value|gmv|rupees)\b/.test(s))reject('Give the unit, for example ₹500 or 15 minutes.');
    if(units.length)s=s.replace(new RegExp('\\b'+metric+'\\b','g'),' ');
    let ref=null, selected=s;
    if(metric==='percent'){
      const boundary=/\b(?:came|come|originated|occurred|happened|were|are|had|received|got|arrived|missed|have|did|qualified|took|cost|worth|priced)\b/.exec(s.slice(s.indexOf('percent')+7));
      if(boundary){
        const i=s.indexOf('percent')+7+boundary.index;
        ref=s.slice(0,i);
        selected=s.slice(i);
      } else {
        // A normalized predicate can follow a noun directly when its
        // finite verb was absorbed into a service term (e.g. missed an ETA).
        const trailing=/\borders?\b(?!.*\bthat\b).*?\b(late|early|ontime|refunded|discounted|fullrefund|partialrefund|waived)\b/.exec(s);
        const pre=/\bpercent (late|ontime|discounted|refunded|early|waived)\b/.exec(s);
        if(pre){ref=s.replace(pre[0],' ');selected=pre[1];}
        else if(trailing&&!/\b(?:and|or|not|no|without|nor)\b/.test(s)){
          const pos=trailing.index+trailing[0].length-trailing[1].length;
          selected=s.slice(pos);ref=s.slice(0,pos);
        }
        else if(/\bpercent of (?:all )?orders? (?:placed )?(?:at|during the) (day|night)\b/.test(s)){
          selected=s.match(/\b(day|night)\b/)[1];ref=s.replace(selected,' ');
        } else reject('Specify both sides. Try “Of late night orders in week 12, what share came from Mumbai?”');
      }
    }
    const clean=t=>t.replace(/\bpercent\b/g,' ').replace(/\s+/g,' ').trim();
    const chosen=scope(clean(selected));
    const base=ref===null?null:scope(clean(ref));
    if(base&&(chosen.tokens.length||chosen.targets.length)&&!/\b(?:all|postlaunch)\b/.test(ref)&&!/\b(?:came|come|originated|occurred|happened)\b/.test(selected)){
      for(const k of ['cities','exclude','weeks','periods','arms'])if(!base[k].length){base[k]=chosen[k];chosen[k]=[];}
    }
    if(base&&chosen.arms.length&&chosen.cities.length&&!/\b(?:all|postlaunch)\b/.test(ref)&&!base.cities.length){
      base.cities=chosen.cities;chosen.cities=[];
    }
    if(base&&chosen.periods.length&&!base.tokens.length&&!/\b(?:all|postlaunch)\b/.test(ref)&&!/\b(?:came|come|originated|occurred|happened)\b/.test(selected)){
      for(const k of ['cities','weeks','arms'])if(!base[k].length){base[k]=chosen[k];chosen[k]=[];}
    }
    if(base&&!distribution&&!(chosen.tokens.length||chosen.cities.length||chosen.periods.length||chosen.weeks.length||chosen.arms.length||chosen.targets.length||chosen.exclude.length))
      reject('Which subset should be divided by the reference orders?');
    const root=base||chosen;
    for(const f of [root,chosen])if(f.pooled)f.cities=unique(f.cities);
    const multi=['cities','periods','arms','weeks'].filter(k=>root[k].length>1&&!(k==='cities'&&root.pooled&&!versus));
    if(versus&&root.tokens.length&&multi.length&&/\b(?:late|refunded|ontime|early|waived|discounted)\b.*\b(?:versus|vs|than)\b.*\b(?:late|refunded|ontime|early|waived|discounted)\b/.test(input))
      reject('Use a common outcome for both comparison groups.');
    if(root.tokens.length&&root.tokens.includes('not')&&root.tokens.includes('or')&&!root.tokens.includes('('))reject('Use parentheses around negated alternatives.');
    const shared=metric==='buyers'&&root.weeks.length===2&&!versus&&/\b(?:both|and)\b/.test(s);
    if(shared&&root.weeks.some(x=>x[0]<9||x[0]!==x[1]))reject('Choose two individual launch weeks.');
    if(multi.length>1||multi.length&&(!shared&&!versus&&!dimension))reject('Use “versus” to compare two scopes or “weeks 9 to 12” for a combined range.');
    if(versus&&(multi.length!==1||root[multi[0]].length!==2||base))reject('Compare exactly two cities, weeks, periods or arms for one metric.');
    if(root.targets.length>1||root.targets.length&&root.tokens.length||base&&(base.targets.length||chosen.targets.length&&(chosen.targets.length!==1||root.tokens.length||chosen.tokens.length||chosen.hours)))reject('Basket thresholds support standalone counts. Use one cutoff and no additional outcome filters.');
    if(metric==='assigned'&&(root.weeks.length||root.periods.length||['week','weeks','period'].includes(dimension)))reject('Assignment is fixed across all launch weeks and hours.');
    if(metric==='perassigned'&&root.weeks.some(w=>w[0]<9))reject('Use post-launch weeks for assignment comparisons.');
    if((base&&chosen.hours)||root.hours&&metric!=='orders')reject('Select whole hours for order counts only.');
    if(metric!=='orders'&&metric!=='percent'&&(root.tokens.length||root.targets.length)
       &&!(root.tokens.length===1&&['buyers','gmv','netgmv','aov'].includes(metric)&&!root.targets.length))reject('These outcomes have order counts only. Try “How many night orders were refunded?”');
    if(root.cities.length&&root.exclude.length)reject('Choose either a city or an exclusion.');
    if(base)for(const k of ['cities','periods','arms','weeks'])if(base[k].length&&chosen[k].length||chosen[k].length>1&&!(k==='cities'&&chosen.pooled))reject('State each scope once, with the denominator first.');
    let split=versus?multi[0]:dimension?({week:'weeks',weeks:'weeks',period:'periods',group:'arms'}[dimension]||'cities'):null;
    if(shared)split=null;
    if(distribution&&(!split||!base||root[split].length))reject('Use a single breakdown across an unrestricted reference group.');
    if(shared&&root.tokens.length)reject('Cross-week intersections cover all order outcomes.');
    if(root.hours&&root.periods.length&&(root.hours[0]>=root.hours[1]||(root.periods[0]===1&&root.hours[1]>4)||(root.periods[0]===0&&root.hours[0]<4)))reject('Check the hour window against the day or night filter.');
    if(root.hours&&root.targets.length)reject('Basket thresholds cannot be combined with individual hours.');
    if(versus&&root.weeks.length===2&&root.cities.length>1)reject('Use one shared time range or city.');
    if(base&&chosen.weeks.length){
      const [lo,hi]=base.weeks[0]||[9,16];
      if(chosen.weeks.some(([a,b])=>a<lo||b>hi))reject('The requested subset falls outside the reference weeks.');
    }
    if(split&&base&&chosen[split].length)reject('Specify one destination or a breakdown, not both.');
    if(multi.length&&multi[0]!==split&&!shared)reject('Specify one dimension for comparison.');
    return {quantile:quant.length?Number(quant[0].slice(5)):null,metric:shared?'shared':metric,root,part:base?chosen:null,split,ranking,difference,versus,distribution};
  }

  function filter(f){
    const [lo,hi]=f.weeks[0]||[9,16];
    const sites=(f.cities.length?f.cities:[0,1,2,3]).filter(c=>!f.exclude.includes(c));
    const b=f.periods[0]??2,a=f.arms[0]??2;
    const place=(c,g)=>sites.includes(c)&&(a===2||a===g);
    const inside=([c,w,n,g])=>place(c,g)&&lo<=w&&w<=hi&&(b===2||n===b);
    return {inside,lo,hi,sites,b,a,place};
  }
  // A cumulative table is materialized only for strata touched by a price query.
  const priceIndex=new WeakMap();
  function basketCount(db,rows,[op,t]){
    if(!Number.isSafeInteger(t)||t<0)reject('Enter a non-negative whole rupee amount.');
    let below=0,eq=0;
    for(const row of rows){
      let bins=priceIndex.get(row);
      if(!bins){
        let rupees=0,total=0;
        bins=db.hist[db.facts.indexOf(row)].split(',').map(code=>{
          const [delta,count=1,exact=0]=code.split('.').map(x=>parseInt(x,36));
          rupees+=delta;
          total+=count;
          return [rupees,total,exact];
        });
        if(total!==row[4])reject('Invalid basket distribution.');
        priceIndex.set(row,bins);
      }
      let left=0,right=bins.length;
      while(left<right){
        const i=(left+right)>>1;
        if(bins[i][0]<t)left=i+1;else right=i;
      }
      below+=left?bins[left-1][1]:0;
      if(bins[left]?.[0]===t)eq+=bins[left][2];
    }
    const n=sum(rows,4);
    return {lt:below,le:below+eq,gt:n-below-eq,ge:n-below,eq}[op];
  }
  // Compile a numeric predicate independently of its subject. Bind the
  // remaining dimensions through the same compiler as ordinary order counts.
  // Never run query text as code, or silently drop an unparsed condition.
  // Bind both members of a choice before scope() can treat OR as pooling.
  // Only comparisons of like entities with one common metric are eligible.
  function bindComparison(s){
    const direction=/\b(?:bigger|larger|higher|greater|smaller|lower|more|fewer)\b/;
    if(!direction.test(s)||/\b(?:than|versus|percent|rs|between)\b/.test(s))return s;
    const dims=[cities,['control','treatment'],['night','day']];
    const choice=/\b(\w+) or (\w+)\b/.exec(s);
    if(!choice||!dims.some(d=>d.includes(choice[1])&&d.includes(choice[2])))return s;
    if(!/\b(?:aov|gmv|netgmv|unit|margin|refundrate|avgtime|orders|buyers|repeatrate)\b/.test(s))return s;
    return s.replace(choice[0],choice[1]+' versus '+choice[2])
      .replace(direction,' ').replace(/\bwhich(?: one)?(?: city| group| arm| period)?\b/g,' ')
      .replace(/\s+/g,' ').trim();
  }

  // Separate an active-buyer denominator from a purchase predicate. A
  // repeated period confirms the scope, a different one implies a cohort.
  function buyerShare(s){
    if(!/\bpercent\b/.test(s)||!/\bbuyers\b/.test(s)||!/\b(?:orders?|times)\b/.test(s))return null;
    const split=/\b(?:made|placed|ordered|bought|had|completed|with|shopped|logged|making|placing) (?=(?:eq|ge|gt|lt|le|between|\d+)\b)/.exec(s);
    if(!split)return null;
    const base=s.slice(0,split.index),condition=s.slice(split.index+split[0].length);
    if(!/\bbuyers\b/.test(base)||/\b(?:assigned|repeat|only|not|perassigned)\b/.test(base))return null;
    const scopeWords=base.replace(/\b(?:percent|of|among|out of|what|which|the|buyers|all|active|distinct|unique|different|from|who|that)\b/g,' ');
    const periods=unique(base.match(/\b(?:night|day)\b/g)||[]);
    const residual=condition.replace(/\b(?:at |during |in the )?(night|day)\b/g,(_,b)=>{
      if(!periods.includes(b))reject('Specify the same period for the buyer group and its purchases, or ask for a separate cohort analysis.');
      return ' ';
    });
    if(/\b(?:week|weeks|mumbai|hyderabad|gurugram|bengaluru|control|treatment)\b/.test(residual))
      reject('Put the city, weeks and group with the buyers before the frequency condition.');
    return (scopeWords+' percent of buyers placed '+residual).replace(/\s+/g,' ').trim();
  }
  function numericPlan(s){
    // Bind a separated repeat threshold only when everything between the
    // purchase verb and the count is a recognized scope, never another clause.
    const qualifiers='((?:(?:at|in|during|for|on|the|night|day|mumbai|bengaluru|hyderabad|gurugram|control|treatment|week \\d+) )*)';
    const frequency=new RegExp('\\bbuyers '+qualifiers+
      '(?:who )?(?:bought|ordered|shopped|purchased|placed orders) '+qualifiers+
      '((?:ge|gt|le|lt|eq) \\d+) times\\b');
    // Shares already bind the population before the predicate in buyerShare.
    // Moving qualifiers after it would change the denominator.
    if(!/\bpercent\b/.test(s))s=s.replace(frequency,'buyers placed $3 orders $1$2').replace(/\s+/g,' ').trim();
    const share=buyerShare(s);
    if(share)s=share;
    if(s.includes('#'))return null;
    const percent=/\bpercent\b/.test(s);
    // Only an explicit, local denominator can be evaluated from a histogram.
    // A question about two different populations stays with the share planner.
    const localShare=/\bpercent of (?:the )?(?:day |night )?(?:active )?(?:buyers|orders)\b/.test(s)
      && !/\b(?:came|from|among|all|overall|entire|out of)\b/.test(s);
    if(percent&&!localShare)return null;
    const currency=/\b(?:rs|rupees|priced|worth|cost|basket value|order value)\b/.test(s);
    const buyers=/\bbuyers\b/.test(s)&&!currency;
    if(!buyers&&!currency)return null;
    if(/\b(?:fee|charge|min|minutes?|quant\d+|avgtime|assigned|perassigned|aov|repeatrate)\b/.test(s))return null;
    if(buyers)s=s.replace(/\b(night|day) buyers ((?:(?:who|that) )?(?:made|placed|had|with) (?:ge|gt|eq|le|lt) \d+ orders) (?:at |during |in the )?\1\b/g,'$1 buyers $2');
    if(buyers)s=s.replace(/\bwho (ordered|placed|made) (.+?) by buyers count\b/g,'buyers $1 $2')
      .replace(/\b(?:ordering|logged|placing|making)\b/g,'placed')
      .replace(/\b(day |night )?order\b/g,'$1orders');
    if(buyers&&!/\b(?:orders|times)\b/.test(s))return null;
    if(buyers&&!/\bbuyers (?:who |that )?(?:(?:have |had )?(?:placed|made|ordered|bought|shopped|completed|had|with|placing|making) )?(?:eq|ge|le|lt|gt|between|\d+|\()/.test(s))return null;
    let t=s.replace(/\bbetween (?:rs )?(\d+) and (?:rs )?(\d+)\b/g,'( ge $1 and le $2 )')
      .replace(/\b(?:rs )?(\d+) to (?:rs )?(\d+)(?= (?:night |day )?orders)/g,'( ge $1 and le $2 )')
      .replace(/\b(?:basket|cart|ticket|bill|order|purchase|transaction) (?:size|amount|total|price|value|worth)\b/g,'worth')
      .replace(/\b(?:basket|bill|cart|ticket) (?=(?:of |was )?(?:gt|lt|eq|le|ge)\b)/g,'worth ')
      .replace(/\b(?:gmv|costs?|worth|priced|price|amount) (?:was |of )?(?=gt|lt|eq|le|ge|\()/g,'')
      .replace(/\b(?:rs|rupees)\b/g,' ').replace(/([()])/g,' $1 ').replace(/\s+/g,' ').trim();
    if(buyers)t=t.replace(/\b(?:placing|making)\b/g,'placed')
      .replace(/\b(\d+) (?=(?:night |day )?(?:orders|times)\b)/g,(x,n,i)=>/(?:eq|ge|gt|le|lt|week|weeks|to) $/.test(t.slice(0,i))?x:'eq '+x);
    const atoms=[];
    t=t.replace(/\b(lt|le|ge|gt|eq) (\d+)\b/g,(_,op,k)=>{
      if(!Number.isSafeInteger(+k))reject('Use a whole number in the available range.');
      atoms.push([op,+k]);return '#'+(atoms.length-1);
    });
    if(buyers&&/\b(?:assigned|repeat|firstpurchase|only|not buyers)\b/.test(s))reject('Count active buyers in one purchase window.');
    if(!atoms.length||!buyers&&atoms.length===1&&!/\bnot #/.test(t))return null;
    const chunk=t.match(/(?:\bnot |\( )*#\d+(?: \))*(?: (?:and|or) (?:not |\( )*#\d+(?: \))*)*/);
    if(!chunk||chunk[0].split('#').length!==atoms.length+1)reject('Join the numeric conditions with AND or OR. Use parentheses to group alternatives.');
    const tokens=chunk[0].split(' ');
    const predicate=expression(tokens,atoms);
    if(percent&&/\b(?:mumbai|hyderabad|gurugram|bengaluru|night|day|treatment|control|week|weeks)\b/.test(t.slice(chunk.index+chunk[0].length)))
      reject('Put the city, week and period before the range to define the denominator.');
    const subject=t.replace(chunk[0],' ').replace(/\bpercent\b/g,'count').replace(/\b(?:times|buyers|distinct|different|unique|active)\b/g,' ')
      .replace(/\s+/g,' ').trim();
    if(currency&&/\bbuyers\b/.test(s))reject('Use an order count for basket ranges. Distinct buyers cannot be inferred from basket totals.');
    if(buyers&&predicate(0)&&atoms.some(([,k])=>k===0))reject('Use a positive purchase count, or specify non-buyers among assigned users.');
    const plan=compile(subject+(/\borders\b/.test(subject)?'':' orders'));
    if(plan.metric!=='orders'||plan.root.tokens.length||plan.root.targets.length||plan.root.hours||plan.part)
      reject('Use a count with city, week, period and experiment filters. Joint outcome data is unavailable for this range.');
    plan.metric=buyers?'buyers':'orders';
    if(percent)plan.metric='percent';
    plan.numeric={predicate,atoms,percent,buyers,label:(buyers?'Orders per buyer':'Gross basket')+' '+tokens.map(x=>{
      if(!x.startsWith('#'))return x;
      const [op,k]=atoms[+x.slice(1)];
      return symbol(op)+(buyers?'':'₹')+k;
    }).join(' ')};
    return plan;
  }

  // Partition the CDF at every threshold. Equality mass is separate so
  // overlapping ranges count each transaction exactly once, including paise.
  function rangeCount(db,rows,{predicate,atoms}){
    const cuts=unique(atoms.map(x=>x[1])).sort((a,b)=>a-b);
    let previous=0,total=0;
    for(const x of cuts){
      const below=basketCount(db,rows,['lt',x]),equal=basketCount(db,rows,['eq',x]);
      if(predicate(x-0.5))total+=below-previous;
      if(predicate(x))total+=equal;
      previous=below+equal;
    }
    if(predicate(cuts.at(-1)+0.5))total+=sum(rows,4)-previous;
    return total;
  }
  function compute(db,plan,f){
    if(plan.division){
      const {source,base}=plan.division;
      const evaluate=metric=>compute(db,{...plan,division:null,metric},f);
      const total=evaluate(source),denom=evaluate(base).value;
      if(!denom)reject('There is no population for this ratio.');
      return {value:total.value/denom,scope:total.scope+' · '+num(denom)+' '+base};
    }
    const {inside,lo,hi,sites,b,a,place}=filter(f);
    const {metric,part}=plan;
    const rows=db.facts.filter(inside),n=sum(rows,4);
    if(!n)reject('There were no deliveries for this selection. Check the week and period.');
    if(plan.clock){
      const {start,end,label}=plan.clock;
      let value=0;
      const accepts=[0,1,2,3].map(k=>f.predicate([0,0,0,0,0,k&1,0,k>>1]));
      for(const [city,week,night,arm] of rows){
        const counts=atob(db.minutes[city+'/'+week+'/'+arm]);
        let code=0;
        for(let j=0;j<counts.length;){
          let byte,scale=1;
          do{
            byte=counts.charCodeAt(j++);
            code+=(byte&127)*scale;
            scale*=128;
          }while(byte&128);
          const i=code>>2;
          if(Number(i<240)!==night||!accepts[code&3])continue;
          if(start<end?i>=start&&i<end:i>=start||i<end)value++;
        }
      }
      return {value,scope:describe(db,f)+' · '+label+' IST · end excluded · order date'};
    }
    if(plan.joint)return jointCount(db,rows,plan,f);
    const gmv=sum(rows,5),refund=sum(rows,6);
    const fixed=b===0||a!==2?0:db.costs.reduce((t,[c,w,v])=>t+(sites.includes(c)&&w>=lo&&w<=hi?v:0),0);
    const margin=sum(rows,9)-fixed;
    let v,ratio,extra='';
    if(plan.numeric){
      const {predicate,label,buyers,percent}=plan.numeric;
      let denominator=buyers?0:n;
      extra=' · '+label+(buyers?' · active buyers only (1+ orders)':'');
      if(buyers){
        if(lo<9)reject('Buyer frequencies cover launch weeks 9–16.');
        v=0;
        db.buyers.forEach(([c,g,l,h,p],i)=>{
          if(place(c,g)&&l===lo&&h===hi&&p===b)
            db.frequencies[i].forEach((count,j)=>{denominator+=count;if(predicate(j+1))v+=count;});
        });
      }else v=rangeCount(db,rows,plan.numeric);
      if(percent){
        ratio=[v,denominator];
        v=100*v/denominator;
      }
    }else if(metric==='quantile'){
      const window=lo===hi?lo:({'1/8':17,'9/16':18,'1/16':19})[lo+'/'+hi];
      const key=[window,sites.length===4?4:sites.length===1?sites[0]:-1,b,a].join('/');
      const j=db.levels.indexOf(plan.quantile);
      if(j<0)reject('Order value percentiles available: '+db.levels.join(', ')+'.');
      v=db.quantiles[key]?.[j];
      if(v==null)reject('Use one city or all cities, and a single week, pre-launch, post-launch or all 16 weeks. At least 20 orders are required.');
      extra=' · P'+plan.quantile+' of gross basket values (linear interpolation)';
    }else if(metric==='assigned'||metric==='perassigned'){
      const assigned=sum(db.assigned.filter(([c,g])=>place(c,g)),2);
      v=metric==='assigned'?assigned:n/assigned;
      if(metric==='perassigned')ratio=[n,assigned];
    }else if(f.hours){
      const [l,h]=f.hours;
      const pos={late:5,refunded:6,discounted:7,lt10:8,le10:9,lt15:10,le15:11}[f.tokens[0]];
      if(lo<9||f.targets.length||f.tokens.length&&(!pos||f.tokens.length>1))reject('Select one launch-period hourly measure.');
      v=sum(db.hours.filter(([c,g,w,t])=>place(c,g)&&w>=lo&&w<=hi&&(l<h?l<=t&&t<h:t>=l||t<h)&&(b===2||b===+(t<4))),pos||4);
      extra=' · '+l+' to '+h+' IST (end excluded)';
    }else if(metric==='buyers'&&f.tokens.length){
      if(f.tokens[0]!=='late'||b===2||lo<9||lo!==hi&&(lo!==9||hi!==16))reject('Late buyers require day or night, for one launch week or all eight.');
      v=sum(db.late.filter(([c,g,p,w])=>place(c,g)&&p===b&&w===(lo===hi?lo:0)),4);
    }else if(['aov','gmv','netgmv'].includes(metric)&&f.tokens.length){
      const kind=({partialrefund:'partial',fullrefund:'full',paidfee:'paid'})[f.tokens[0]]||f.tokens[0];
      const subset=db.amounts.filter(([w,outcome])=>w>=lo&&w<=hi&&kind===outcome);
      if(!subset.length||sites.length!==4||b!==2||a!==2||subset.some(r=>r[3]===null))reject('Outcome amounts are available across all cities, arms and hours together.');
      v=sum(subset,metric==='netgmv'?4:3)/(metric==='aov'?sum(subset,2):1);
    }else if(metric==='percent'||f.tokens.length){
      const subset=db.cells.filter(r=>inside(r)&&f.predicate(r));
      v=sum(subset,9);
      if(part){
        if(!v)reject('No matching reference orders. The percentage is undefined.');
        const destination=filter({...part,weeks:part.weeks.length?part.weeks:[[lo,hi]]});
        const k=part.targets.length?basketCount(db,rows.filter(destination.inside),part.targets[0]):
          sum(subset.filter(r=>destination.inside(r)&&part.predicate(r)),9);
        ratio=[k,v];v=100*k/v;
        extra=' · subset '+describe(db,part,true);
      }
    }else if(f.targets.length){
      v=basketCount(db,rows,f.targets[0]);
    }else if(metric==='shared'){
      let [u,w]=f.weeks.map(x=>x[0]).sort((a,b)=>a-b);
      if(u===w)reject('Use two distinct weeks.');
      v=sum(db.events.filter(([c,g,p,l,h])=>place(db.cities.indexOf(c),+(g==='free_delivery'))&&p===(b===2?'all':period[b])&&l===u&&h===w),5);
      extra=' and '+w;
    }else if(['subsequent','repeatvolume','repeat','buyers','repeatrate','frequency','buyerspend','netbuyerspend'].includes(metric)){
      const buyers=db.buyers.filter(([c,g,l,h,p])=>place(c,g)&&l===lo&&h===hi&&b===p);
      const total=sum(buyers,5),repeat=sum(buyers,6);
      v={subsequent:n-total,repeatvolume:n-total+repeat,buyers:total,repeat,repeatrate:100*repeat/total,frequency:n/total,buyerspend:gmv/total,netbuyerspend:(gmv-refund)/total}[metric];
      if(metric==='repeatrate')ratio=[repeat,total];
      if(metric==='netbuyerspend')extra=' · '+num(total)+' distinct purchasers · GMV less refunds';
      if(metric==='buyerspend')extra=' · '+num(total)+' distinct purchasers · before discounts and refunds';
    }else{
      v={orders:n,gmv,netgmv:gmv-refund,aov:gmv/n,margin,unit:margin/n,refundsum:refund,
         refundrate:100*refund/gmv,avgtime:sum(rows,10)/n,discounts:sum(rows,7),fees:sum(rows,8),
         revenue:.22*(gmv-sum(rows,7))+sum(rows,8)}[metric];
      if(['unit','margin'].includes(metric))extra=a===2?' · after applicable store cost, before refunds':' · before shared store cost and refunds';
    }
    if(!Number.isFinite(v))reject('No measurable result in this selection.');
    return {value:v,ratio,scope:describe(db,f)+extra};
  }
  function describe(db,f,short=false){
    const {sites,lo,hi,b,a}=filter(f);
    return [(!short||f.cities.length||f.exclude.length)&&(sites.length===4?'All cities':sites.map(i=>db.cities[i]).join(', ')),
            (!short||b!==2)&&period[b],(!short||f.weeks.length)&&(lo===hi?'week '+lo:'weeks '+lo+'–'+hi),
            (!short||a!==2)&&arms[a],f.tokens.join(' ').replace(/(lt|gt|le|ge|eq)(10|15)/g,(_,o,m)=>symbol(o)+m+' min'),
            ...f.targets.map(([op,t])=>'GMV '+symbol(op)+'₹'+t)].filter(Boolean).join(' · ');
  }
  function symbol(op){return {lt:'<',gt:'>',le:'≤',ge:'≥',eq:'='}[op];}
  function format(v,m){
    if(['repeatrate','refundrate','percent'].includes(m))return num(v,2)+'%';
    if(m==='perassigned')return num(v,4);
    if(['subsequent','repeatvolume','assigned','orders','buyers','repeat','shared'].includes(m))return num(v);
    if(['frequency','avgtime'].includes(m))return num(v,2);
    return '₹'+num(v,2);
  }
  function summary(db,input){
    const t=input.toLowerCase().trim().replace(/[?.!]$/,'');
    const display=(text,detail)=>({ok:true,text,detail,metric:'report',rows:[]});
    if(/^(?:how many (?:duplicate (?:order )?rows|duplicates) (?:did you remove|were removed)|how many raw rows (?:have timestamps in utc|were in utc))$/.test(t)&&db.answers){
      const utc=t.includes('utc');return display(db.answers[utc?10:9],utc?'Rows marked UTC before cleaning':'Duplicate order rows removed before test exclusions');
    }
    if(/^(?:how many|count) (?:launch )?nights (?:were there|since launch)$/.test(t))
      return display('56 nights','Eight complete weeks · 28 September through 22 November 2026.');
    // A change to the fee is an intention-to-treat contrast. Accept only
    // network-level phrasing and keep any unknown subgroup out of the result.
    const prediction=t.replace(/\b(?:stop|stopped|quit|discontinue|discontinued) waiving (?:the )?(?:delivery )?fees?\b/g,'restore the fee')
      .replace(/\b(?:all (?:customers|users|buyers)|everyone|everybody) (?:has to |had to |would )?pay(?:s)? (?:the )?delivery fee\b/g,'everyone pays')
      .replace(/\b(?:earn|bring in|see|receive|get|handle) (?:in )?the next\b/g,'next');
    if(/\b(?:forecast|estimate|expected|expect|predict|projection|projected|anticipate|would we see|would we get)\b/.test(prediction)&&
       /\b(?:orders|deliveries|demand|volume)\b/.test(prediction)&&db.scenarios){
      const options=[
        /\b(?:everyone|everybody|all (?:users|buyers|customers)) (?:pays?|is charged|are charged)(?: (?:the )?(?:₹?25|fee|delivery fee))?\b|\b(?:restore|reinstate|bring back) (?:the )?(?:delivery )?fee\b|\b(?:end|stop|remove) (?:the )?(?:waiver|free delivery)\b/,
        /\b(?:everyone|everybody|all (?:users|buyers|customers)) (?:gets?|receives?) free delivery\b|\bfree delivery for (?:everyone|all)\b/,
        /\b(?:unchanged fees|current fees|status quo|no change|current offer)\b/
      ];
      const ids=options.map((re,i)=>re.test(prediction)?i:-1).filter(i=>i>=0);
      if(ids.length===1){
        const residual=prediction.replace(options[ids[0]],'').replace(/\b(?:next month|(?:4|four)[ -]weeks?|28 (?:days|nights))\b/g,'')
          .replace(/\b(?:how|many|forecast|estimate|see|get|what|is|the|total|our|we|should|would|can|if|assuming|expected|expect|predict|projection|projected|anticipate|number|of|night|overnight|orders|deliveries|demand|volume|in|for|at|over|next|with|under|are|when|do|please)\b|[\s,]/g,'');
        if(!residual&&!/\b(?:daytime|day orders|day deliveries)\b/.test(prediction)){
          const r=db.scenarios.find(x=>x.scenario.startsWith(['Everyone pays','Everyone gets','Offer stays'][ids[0]]));
          if(r)return {...display(r.scenario+' · '+num(+r.orders)+' night orders (80% model interval '+num(+r.lo80)+'–'+num(+r.hi80)+').',
            'Network · all stores open · 23 Nov–20 Dec 2026 · 28 nights, not a calendar month. Limited backtest coverage.'),
            metric:'policyForecast',value:+r.orders};
        }
      }
    }
    const comparison=t
      .replace(/\b(?:delivery |shipping )?fee (?:holiday|waiver|suspension)\b/g,'waiver')
      .replace(/\b(?:free shipping|no delivery charge|zero delivery fee|waived delivery fees?)\b/g,'free delivery')
      .replace(/\b(?:move the needle|make a difference|have an impact|have an effect|make a dent)\b/g,'affect')
      .replace(/\b(?:ordering frequency|order frequency|orders per assigned (?:customer|person)|purchase frequency)\b/g,'orders per assigned user')
      .replace(/\b(?:closing|ending|final|last) (?:14 nights|14 days)\b/g,'last fortnight')
      .replace(/[’']/g,'').replace(/\bwhats\b/,'what is')
      .replace(/\b(?:night|overnight) (?:demand|order volume|order|deliveries)\b/g,'night orders')
      .replace(/\b(?:the offer|the promotion|the incentive|the free delivery offer|the fee holiday)\b/g,'waiver')
      .replace(/\b(?:initial|earliest)\b/g,'first').replace(/\b(?:closing|latest)\b/g,'last')
      .replace(/\b(?:fortnight|14 days)\b/g,'two weeks').replace(/\b(?:go up|rise|grow|jump|surge|increase)\b/g,'boost');
    const window=/\b(first|opening|last|final) (?:two|2) weeks\b/.exec(comparison);
    if(window&&/\b(?:waiver|free delivery)\b/.test(comparison)&&/\b(?:volume|orders)\b/.test(comparison)&&
       !comparison.replace(window[0],'').replace(/\b(?:what|is|were|did|happened|to|under|with|was|how|does|compare|versus|control|impact|effect|on|the|waiver|fee|still|boost|lift|night|volume|in|orders|during|free|delivery|by|how|much|change|affect|per|assigned|user|from|over|launch|of|at)\b|[\s,]/g,'')){
      const first=/first|opening/.test(window[1]);
      const [v,l,h]=db.windows[first?'first':'last'];
      return {...display('Night orders per assigned user rose '+num(v,1)+'% (95% CI '+num(l,1)+'% to '+num(h,1)+'%). '+(l<=0?'Inconclusive.':''),
        'Free versus control · launch weeks '+(first?'1–2':'7–8')+' · exploratory'),metric:'experimentEffects',value:v};
    }
    const policy=t.replace(/,/g,' ').replace(/\b(?:scrap|drop|remove|eliminate) (?:the )?(?:delivery )?(?:charge|fee)\b/g,'policy')
      .replace(/randomi[sz]ed/g,'assigned').replace(/\b(?:waiv(?:e|ed|ing)|dropp(?:ed|ing)|remov(?:e|ed|ing)|eliminat(?:e|ed|ing)) (?:the )?(?:(?:midnight|night|delivery) )*fee\b|\b(?:fee waiver|free (?:night )?delivery)\b/g,'policy')
      .replace(/\b(?:per|for each) (?:randomly )?assigned (?:customer|user|buyer)s?\b/g,'perassigned');
    if(/\bpolicy\b/.test(policy)&&/\b(?:margin|contribution)\b/.test(policy)&&/\bperassigned\b/.test(policy)&&
       policy.split(/\s+/).every(w=>/^(?:if|do|forfeit|how|much|what|did|we|the|in|give|up|drop|by|from|our|a|of|was|were|is|does|cost|us|lost|lose|change|impact|effect|on|night|midnight|variable|contribution|margin|perassigned|policy|affect|reduce|decrease|loss|difference|with|without)$/.test(w))){
      const [paid,free]=db.armMargin;
      return {...display('Night contribution fell by ₹'+num(paid-free,2)+' per assigned user. Free ₹'+num(free,2)+' vs control ₹'+num(paid,2)+'.',
          'Weeks 9–16 · all assigned users · before shared store cost and refunds.'),metric:'experimentEffects',value:free-paid};
    }
    const waiver=/\b(?:waiving the (?:delivery )?fee|free delivery|fee waiver|dropping the fee)\b/.test(t);
    const extensive=/\b(?:conversion|convert|try nights|new buyers|new customers|more people)\b/.test(t);
    const intensive=/\b(?:frequency|more often|orders per (?:person|user|customer|buyer)|more orders)\b/.test(t);
    const experimentWords=new Set(('did does do was is were has had the a an us our more just or and only to get bring boost improve increase raise cause drive lead encourage affect attract change result mainly mostly really make how much versus vs people try nights night orders per order person user customer buyer conversion frequency new customers buyers often convert delivery free waiving dropping fee waiver').split(' '));
    if(waiver&&extensive&&intensive&&t.replace(/[,?]/g,'').split(' ').every(word=>experimentWords.has(word)))
      return {...display(db.effects,'All assigned users · weeks 9–16. Buyer-only comparisons are descriptive.'),metric:'experimentEffects'};
    const q=/^(?:show )?q(?:uestion)?\s*(1[012]|[1-9])$/.exec(t);
    if(q&&db.answers)return display(db.answers[+q[1]-1],'Published answer '+q[1]+' · see the 12 answers and SQL link below.');
    if(/^(?:what (?:was|is) the )?(?:experiment )?night orders per assigned user(?: and (?:the )?(?:% )?lift)?$/.test(t)&&db.answers)
      return display(db.answers[11],'Assigned users include non-buyers · free versus control · weeks 9–16.');
    if(/^(?:did free delivery work|what (?:was|is) the (?:experiment result|lift|impact of free delivery)|should we (?:keep|stop) free delivery|did the fee waiver work)$/.test(t))
      return display(db.experiment,'All assigned users · weeks 9–16 · before shared store cost.');
    if(/^(?:(?:what is the |show |give me the )?(?:4.week |four.week )?forecast(?: for)?(?: night (?:orders|demand))?(?: for the next (?:4|four) weeks)?|how many night orders (?:should we expect|are forecast) (?:in |over )?the next (?:4|four) weeks)$/.test(t))
      return display(db.forecast,'Network · all stores open · 23 Nov–20 Dec · 80% model intervals.');
    if(/^(?:do night (?:users|buyers|customers) order more during the day(?: too)?|did night delivery build a habit)$/.test(t))
      return display(db.day,'Day orders per user · weeks 9–16. Night users selected themselves. Both arms had access.');
    return null;
  }
  // Bind each operand independently. Only omitted dimensions inherit a common
  // qualifier. Never flatten pairs into a Cartesian product of cities and weeks.
  function operands(input){
    const text=input.trim().replace(/[?.!]+$/,'');
    const prefix=/^(?:(?:please )?compare|(?:what (?:is|was) (?:the )?)?(?:difference|gap) between)\s+/i;
    const gap=/^(?:what (?:is|was) (?:the )?)?(?:difference|gap) between\s+/i.test(text);
    const sep=gap?/\s+and\s+/i:prefix.test(text)?/\s+(?:vs\.?|versus|against|to|with|and)\s+/i:
      /\s+(?:vs\.?|versus|against|compared (?:with|to))\s+/i;
    const parts=text.replace(prefix,'').split(sep);
    if(parts.length!==2)return null;
    const normalized=parts.map(normalize);
    const metric=/\b(?:aov|netgmv|gmv|unit|margin|orders|buyers|refundrate|repeatrate|avgtime|quant\d+)\b/;
    const measures=normalized.map(x=>x.match(metric)?.[0]);
    if(!measures.some(Boolean))return null;
    // A single named metric can govern both operands.
    const plans=parts.map((x,i)=>{
      const measure=measures[1-i];
      if(!measures[i]&&measure)x=(measure.startsWith('quant')?'P'+measure.slice(5)+' order value':measure)+' '+x;
      try{return compile(x)}catch{return null}
    });
    if(plans.some(x=>!x||x.split||x.part||x.metric==='shared'))return null;
    const [a,b]=plans;
    if(a.metric!==b.metric||a.quantile!==b.quantile)reject('Use the same measure on both sides.');
    const axes=['cities','periods','weeks','arms'];
    if(plans.some(x=>x.root.exclude.length||x.root.hours||x.root.targets.length||x.root.tokens.length))return null;
    const differences=axes.filter(k=>a.root[k].length&&b.root[k].length&&JSON.stringify(a.root[k])!==JSON.stringify(b.root[k]));
    if(differences.length<2 && !(differences.length===1&&measures.every(Boolean)))return null;
    for(const k of axes){
      if(!a.root[k].length)a.root[k]=b.root[k];
      if(!b.root[k].length)b.root[k]=a.root[k];
    }
    return {plans,gap};
  }
  // Keep the population separate from the measured event. This also
  // supports active-buyer, assigned-user and order denominators.
  function population(db,s){
    const medianTime=/\bquant50 (?:day |night )?delivery (?:time|duration)\b/.test(s);
    const conversion=/\bconversion rate\b/.test(s);
    const exclusive=/\bonly (?:at |during )?(?:day|night)\b/.test(s);
    const first=/\bfirst (?:day|night) order\b/.test(s);
    const notActive=/\bnot (?:order|place|placed|ordered)\b/.test(s);
    const active=/\bactive (?:assigned|buyers)\b/.test(s);
    const assigned=/\bassigned\b/.test(s);
    const hourly=/\b(?:am|pm)\b/.test(s)&&/\bpercent\b/.test(s);
    const cohort=/\b(?:for|from|by|did) (day|night) buyers\b/.exec(s);
    const absent=/\bbuyers who not placed a (day|night) order\b/.exec(s);
    const share=/\bpercent\b/.test(s)||conversion;
    const event=/\b(?:placed|ordered|place|made|order(?= at| during| in))\b/.exec(s);
    const userEvent=event&&!/\bboth weeks?\b|\band again\b|\bweeks? \d+ and\b/.test(s)&&(active||assigned||first||notActive||exclusive||!share&&/\b(?:how many|count|number of)\b/.test(s)&&!s.slice(0,event.index).includes('orders'))&&/\b(?:buyers|assigned)\b/.test(s.slice(0,event.index));
    if(userEvent&&!share&&!active&&!assigned&&!first&&!notActive&&!exclusive&&!cohort&&!absent&&/\boutside\b/.test(s))return;
    if(!medianTime&&!conversion&&!hourly&&!userEvent&&!cohort&&!absent&&!(exclusive&&/\bbuyers who shopped\b/.test(s)))return;
    if(/\b(?:versus|vs|compare|difference|by city|by week|which city)\b/.test(s))return;
    function one(t){
      const f=scope(t.replace(/\s+/g,' ').trim());
      if(['arms','weeks','periods','cities'].some(k=>f[k].length>1)||f.targets.length||f.exclude.length||
         (!hourly&&(f.tokens.length||f.hours))||filter(f).lo<9)
        reject('Use one post-launch window, one city or all cities, and one buyer definition.');
      return f;
    }
    function answer(metric,value,f,detail,denom){
      if(denom===0)reject('No matching denominator.');
      const ratio=denom===undefined?undefined:[value,denom];
      if(ratio){value=value*100/denom;metric='percent'}
      if(!Number.isFinite(value))reject('No published result at that resolution.');
      const description=detail+' · '+describe(db,f);
      return {ok:true,metric,value,rows:[{label:'',value,ratio,scope:description}],
        text:(metric==='minutes'?value+' minutes':format(value,metric))+(ratio?' ('+ratio.map(x=>num(x)).join(' / ')+')':''),
        detail:description};
    }
    if(medianTime){
      if(share||/\b(?:how many|number of|count)\b/.test(s))reject('Ask for one delivery statistic.');
      const f=one(s.replace('quant50','').replace(/delivery (time|duration)/,''));
      const {lo,hi,b,a,sites}=filter(f);
      const key=[sites.length===4?'All':db.cities[sites[0]],['control','free_delivery','All'][a],
        lo===hi?lo:lo===9&&hi===16?0:-1,b===2?'all':period[b]].join('|');
      return answer('minutes',db.medians[key],f,'Median delivery time');
    }
    if(hourly){
      const clauses=s.replace(/^(?:out of|among|of) (.+) what percent /,'percent of $1 ').replace('percent','').split(/\b(?:were|are)\b/);
      if(clauses.length!==2)return;
      const base=one(clauses[0]),part=one(clauses[1]);
      if(base.periods.length||part.periods.length||base.tokens.length||part.tokens.length>1||!!base.hours===!!part.hours)return;
      for(const k of ['weeks','cities','arms']){
        if(part[k].length&&base[k].length)reject('Specify the reference and subset separately.');
        if(!part[k].length)part[k]=base[k];
      }
      part.hours=part.hours||base.hours;
      const total=f=>{
        const {place,lo,hi}=filter(f),[start,end]=f.hours||[0,24];
        const rows=db.hours.filter(([c,g,w,h])=>place(c,g)&&w>=lo&&w<=hi&&(start<end?h>=start&&h<end:h>=start||h<end));
        const token=f.tokens[0];
        if(token==='ontime')return sum(rows,4)-sum(rows,5);
        const pos={late:5,refunded:6,discounted:7,lt10:8,le10:9,lt15:10,le15:11}[token];
        if(token&&!pos)reject('This hourly outcome is unavailable.');
        return sum(rows,pos||4);
      };
      return answer('percent',total(part),base,'Hourly share · '+part.hours.join('–')+' IST · '+describe(db,part)+' / reference',total(base));
    }
    if(cohort||absent||(exclusive&&/\bbuyers who shopped\b/.test(s))){
      const basket=/\baov\b/.test(s);
      if(!basket&&!/\borders\b/.test(s))return;
      const f=one(s.replace(cohort?.[0]||absent?.[0]||'buyers who shopped only','').replace(/\b(?:aov|percent)\b/g,''));
      const {inside,b}=filter(f);
      if((b===2&&!cohort)||basket&&share)reject('Specify day or night orders and one buyer cohort.');
      if(!basket&&/\b(?:gmv|margin|buyers per|quant\d+|assigned|frequency)\b/.test(s))reject('For cohorts choose order count, share or average order value.');
      const other=cohort?.[1]||absent?.[1]||period[1-b];
      const inverse=!!absent||exclusive;
      const rows=db.mix.filter(inside).filter(r=>Boolean(r[4]&(1<<period.indexOf(other)))!==inverse);
      const n=sum(rows,5);
      return answer(basket?'aov':'orders',basket?sum(rows,6)/n:n,f,
        (basket?'AOV':'Orders')+' · buyers '+(inverse?'without':'with')+' a '+other+' purchase in weeks 9–16',
        share?sum(db.facts.filter(inside),4):undefined);
    }
    const clean=t=>t.replace(/\ball cities\b/g," ").replace(/\b(?:percent|distinct|unique|different|active|assigned|buyers|not|only|conversion rate|first)\b/g,' ');
    if(/\b(?:gmv|aov|repeat|per|late|discounted|refunded|ontime)\b/.test(s))return;
    if(!conversion&&!/\b(?:how many|number of|count|percent)\b/.test(s))return;
    if(notActive&&!active&&!assigned&&!/\b(?:count|how many|number of|percent) (?:\w+ )?buyers\b/.test(s))return;
    const f=one(clean(s)),{b,lo,hi,place}=filter(f);
    const buyers=p=>sum(db.buyers.filter(([c,a,l,h,v])=>place(c,a)&&l===lo&&h===hi&&v===p),5);
    if(first){
      if(share||notActive||exclusive||b===2)reject('Ask for first-time buyer counts in a single period.');
      const count=sum(db.events.filter(([c,a,p,w,end])=>!end&&place(db.cities.indexOf(c),+(a==='free_delivery'))&&w>=lo&&w<=hi&&p===period[b]),5);
      return answer('buyers',count,f,'First observed '+period[b]+' purchase since launch');
    }
    const base=event?one(clean(s.slice(0,event.index))):f;
    const assignedTo=zone=>sum(db.assigned.filter(([c,a])=>filter(zone).place(c,a)),2);
    if(exclusive&&(b===2||notActive||share))reject('Specify one exclusive buyer period.');
    const n=exclusive?buyers(2)-buyers(1-b):buyers(b);
    const total=active?buyers(2):assignedTo(f);
    const den=active?total:assignedTo(base);
    if(share&&notActive&&total!==den)reject('Name a single cohort for non-conversion.');
    return answer('buyers',notActive?total-n:n,f,(exclusive?'Exclusive buyers':notActive?'Non-buyers':'Buyers')+
      (share||notActive?(active?' among active buyers':' among assigned users · '+describe(db,base)):''),
      share?den:undefined);
  }
  // Normalize semantic roles before binding dimensions. Keep unrecognized
  // qualifiers for the compiler to reject, rather than silently losing scope.
  function businessLanguage(s){
    if(/\b(?:night|overnight|nighttime)\b/.test(s)&&!/\b(?:day|daytime|days)\b/.test(s)&&
       /\b(?:aov|gmv|average|mean|ticket size|margin per order)\b/.test(s)&&!/\b(?:how many|count|percent|share|number|distinct|unique|repeat)\b/.test(s)){
      s=s.replace(/\b(?:users|customers|buyers) who (?:got|received|had) free delivery\b/g,'treatment');
    }
    // Interpret business units and reporting dimensions before generic tokens
    // such as "over", "order" or "return" acquire comparison meanings.
    return s
      .replace(/\bnet gmv per (?:active )?(?:buyer|shopper|customer)\b/g,'netbuyerspend')
      .replace(/\b(?:how much (?:did|does|do) (?:each |the average )?(?:active )?(?:customers?|buyers?|shoppers?) spend on average|how much (?:did|does) (?:each |the average )(?:active )?(?:customer|buyer|shopper) spend|(?:average |mean )?(?:gross gmv|gmv|spending|spend) per (?:active )?(?:buyer|customer|shopper))\b/g,'buyerspend')
      .replace(/\b(?:earnings|profit|margin|contribution(?: margin)?|loss) (?:on each|per|for (?:each|every)|on every|per completed) (night |overnight |day |daytime )?(?:transaction|purchase|checkout|drop|shipment|dispatch)\b/g,'$1margin per order')
      .replace(/\bover (?:the )?(?:full |entire )?(?:post[- ]launch|launch) period\b/g,'since launch')
      .replace(/\b(?:rank|sort|order|list|show) (?:all |the )?(?:(?:four|4) )?(cities|markets|weeks|groups) (?:in |by )?(ascending|descending) order (?:of|by) /g,'rank $1 by $2 ')
      .replace(/\b(?:rank|sort|order) (?:the |all )?(?:four|4) (?:cities|markets)\b/g,'rank cities')
      .replace(/\b(?:from )?(best|worst) to (?:worst|best)\b/g,'$1')
      .replace(/\b(?:per|for each|on each) (night |overnight |daytime |day )?(?:drop|shipment|dispatch)\b/g,'per $1delivery')
      .replace(/\b(?:typical|average|mean) (?:spend|bill|outlay) (?:on|for|per) (?:a |an |each )?(?:late[- ])?(night |overnight |daytime |day )?(?:basket|order|delivery|cart)\b/g,'$1aov')
      .replace(/\btypical (?:shopping )?(?:basket|ticket|cart) (?:size|spend|worth|value)\b/g,'aov')
      .replace(/\b(?:what|which) (?:portion|percentage|fraction|share|percent) of (?:gross sales|gmv|gross merchandise value) (.+?) (?:was refunded|was returned|came back as refunds|went to refunds)\b/g,'refund rate $1')
      .replace(/\b(mondays?|tuesdays?|wednesdays?|thursdays?|fridays?|saturdays?|sundays?),\s*(?:and |or )?(?=(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))/g,'$1 or ');
  }
  function paraphrase(input){
    return businessLanguage(input.toLowerCase().replace(/\s+/g,' ').trim())
      .replace(/\b(?:now |please )?(?:can you |could you )?(?:tell me |show me )?(?:how much )?(?:money |cash )?(?:did|do) we (pocket|clear|retain|lose|earn|make) (?=(?:on each|per|for each) )/g,'how much did we $1 ')
      .replace(/\b(?:posted|saw|recorded|had|reported|generated|made|incurred)?\s*(?:the )?(largest|greatest|biggest|smallest|least|highest|lowest) (loss|profit|gain|shortfall) (?:on every|on each|for each|per) (night |overnight |day |daytime )?(?:basket|order|delivery)\b/g,
        (_,size,type,period)=>(/loss|shortfall/.test(type)!==/smallest|least|lowest/.test(size)?' lowest ':' highest ')+(period||'')+'margin per order')
      .replace(/\bunit (?:contribution(?: margin)?|profit|margin) (?:on|for) (night|overnight|daytime|day) (?:deliveries|orders|baskets)\b/g,'$1 margin per order')
      .replace(/\b(?:after (?:paying|covering|deducting)|including|inclusive of) (?:the )?(?:fixed )?store (?:costs?|expenses|overheads?)\b/g,match=>/\b(?:margin|contribution|profit|loss)\b/i.test(input)&&!/\b(?:arm|treatment|control|treated|waiver|free|group)\b/i.test(input)?'':match)
      .replace(/\b(?:what|which) (?:share|percentage|fraction|portion|percent) of (.*?)\b(?:gross sales|sales|gmv|basket value) (?:was|were|went|came) (?:returned as refunds|refunded|back as refunds|to refunds)\b/g,'refund rate for $1')
      .replace(/\b(?:in )?(?:ascending(?: order)?|lowest to highest|low to high|smallest first)\b/g,'lowest')
      .replace(/\b(?:in )?(?:descending(?: order)?|highest to lowest|high to low|largest first)\b/g,'highest')
      .replace(/\b(?:sort|order) (?:the )?(?=(?:cities|weeks|groups) by\b)/g,'rank ')
      .replace(/\b(?:treated|experimental|intervention) (users|customers|buyers)\b/g,'treatment $1')
      .replace(/\b(?:treated|test|experimental|intervention) (?:cohort|group|arm)\b|\btreated\b/g,'treatment')
      .replace(/\b(?:untreated|holdout|comparison) (users|customers|buyers)\b/g,'control $1')
      .replace(/\b(?:untreated|holdout|comparison) (?:cohort|group|arm)\b|\b(?:untreated|hold[ -]?outs?)\b/g,'control')
      .replace(/\b(?:thinnest|slimmest|leanest|meagrest)\b(?= (?:(?:overnight|night|day|daytime|unit) )*(?:margin|contribution|profit))/g,'lowest')
      .replace(/\b(?:average|mean|avg) ((?:day|night|overnight|daytime) )?(?:checkout|order|transaction|basket|ticket) (?:spend|outlay|expenditure)\b/g,'$1aov')
      .replace(/\b(?:excluding|except|without|excluding all|leaving out) (?:the )?(?:refunds?|refunded orders|orders with refunds?|reimbursements?)\b/g,'not refunded')
      .replace(/\b(?:how much (?:did|do|are|were) we (?:lose|make|earn|bleed|burn|pocket|clear|net|retain|losing|making|earning|pocketing) (?:on each|for each|per)|(?:our )?(?:loss|profit|earnings|cash burn) per) (night |overnight |day |daytime )?(?:order|delivery|basket|transaction|purchase|checkout)\b/g,'$1margin per order')
      .replace(/\b(?:across|on) all (?:seven )?days of the week\b/g,'')
      .replace(/\bafter (\d+ *am) (?:but |and )?before (\d+ *am)\b/g,'from $1 to $2')
      .replace(/\b(?:what|which) (?:portion|share|percentage|fraction) of (?:the )?(?:money spent on|gmv of|value of) (.+?) (?:came back as refunds|was refunded)\b/g,'refund rate for $1')
      .replace(/\bmarkets?\b/g,x=>x==='market'?'city':'cities')
      .replace(/\b(?:lost|loses|burned|bled) (?:the )?(least|most) (?:cash |money )?per (overnight |night |day )?(?:delivery|order)\b/g,
        (_,direction,band)=>(direction==='least'?'highest ':'lowest ')+(band||'')+'margin per order')
      .replace(/((?:highest|lowest) (?:overnight |night |day )?margin per order) (?:after paying for (?:the )?stores|after (?:fixed )?store costs?|once store costs are included)\b/g,'$1')
      .replace(/\b(?:for every|out of every|per) (?:100|hundred|one hundred) (.+?orders\b.*?)[, ]+how many\b/g,'what percent of $1')
      .replace(/\bmissed (?:the |their |its )?(?:delivery )?promise\b/g,'were late')
      .replace(/\b(overnight|night) (orders\b.*?)before ([1-4])\s*am\b/g,'$1 $2from 12 am to $3 am')
      .replace(/\btypical (?=[^?]*on average\b)/g,'')
      .replace(/\b(worst|best) first\b/g,'$1')
      .replace(/\b(?:bled|lost|burned|burnt|loses|lost us) (?:the )?most (?:cash|money) per (night |day )?(?:delivery|order)\b/g,'lowest $1margin per order')
      .replace(/(lowest (?:night |day )?margin per order) (?:once|after|including) (?:fixed )?store costs?(?: are included)?/g,'$1')
      .replace(/\b(?:typical )?(basket|cart|order|ticket) (?:cost|worth|value) on average\b/g,'aov')
      .replace(/\b(?:mean|average) (night |day )?(?:basket|cart|ticket) (?:spend|cost|size|amount|value)\b/g,'$1aov')
      .replace(/\b(?:exceeded|exceeding|costing more than) (?=₹|rs|inr)/g,'above ')
      .replace(/\b(?:fell below|costing less than) (?=₹|rs|inr)/g,'below ');
  }
  const weekdays=['monday','tuesday','wednesday','thursday','friday','saturday','sunday'];
  function jointPlan(s){
    const calendar='(?:(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekday|weekend)s?)';
    const day=new RegExp('\\b(?:(not|except|excluding|outside) )?(?:on |during )?('+calendar+'(?: (?:or|and) (?:on )?'+calendar+')*)\\b').exec(s);
    const days=day?.[2].split(/ (?:or|and) (?:on )?/).map(d=>d.replace(/s$/,''));
    const union=day&&!day[1]&&/^ or (?:late|ontime|refunded)\b/.test(s.slice(day.index+day[0].length));
    if(union){
      if((s.match(/\b(?:or|late|ontime|refunded|and|not|rs)\b/g)||[]).length!==2)reject('Use one weekday and one outcome for this union.');
      s=s.replace(day[0]+' or ',day[0]+' ');
    }
    if(day)s=s.replace(/\bbefore ([1-9]|1[01]) (am|pm)\b/g,'from 12 am to $1 $2');
    if(day)s=s.replace(day[0],' ').replace(/\s+/g,' ').trim();
    if(day&&/\bor\b/.test(s)&&!/\b(?:late|ontime|refunded) or (?:late|ontime|refunded)\b/.test(s))
      reject('Use one calendar filter. OR can join delivery outcomes only.');
    const first=/\b(?:came )?from first time buyers\b/.exec(s);
    const price=/\b(lt|le|ge|gt|eq) rs (\d+)\b/.exec(s);
    if(!day&&!first&&!(price&&/\b(?:late|ontime|refunded)\b/.test(s)))return null;
    if(!/\borders\b/.test(s)||/\b(?:percent|except|excluding|without|before|after)\b/.test(s))return null;
    if(/\bor\b/.test(s)&&(!day||!/\b(?:late|ontime|refunded) or (?:late|ontime|refunded)\b/.test(s)))return null;
    if(first&&price)reject('Price cutoffs are unavailable for first purchases.');
    const match=first||price;
    if(match){
      const left=s.slice(0,match.index),right=s.slice(match.index+match[0].length);
      if(/\bnot\s*$/.test(left)||/\b(?:lt|le|ge|gt|eq|rs)\b/.test(left+right))
        reject('Use one positive condition and a single whole-rupee cutoff.');
      s=left+' '+right;
    }
    const amount=price&&/\b(?:total )?gmv (?:of|for)\b/.test(s);
    const plan=compile(amount?s.replace(/\b(?:total )?gmv (?:of|for)\b/,'count'):s);
    if(amount&&(day||plan.root.arms.length||plan.split==='arms'||plan.root.tokens.join(' ')!=='late'))
      reject('Filtered GMV needs late orders across both groups and all weekdays.');
    if(plan.root.hours&&(!day||price||first||plan.root.tokens.length))
      reject('Calendar and hour windows support order counts without additional outcome filters.');
    if(plan.metric!=='orders'||plan.part||plan.root.targets.length||
       plan.root.tokens.some(t=>!['late','ontime','refunded','and','or','not'].includes(t))||
       (first&&plan.root.tokens.length))reject('Use delivered order counts with compatible outcomes.');
    if(amount)plan.metric='gmv';
    plan.joint={union,days,weekday:days?.join(' or '),negative:!!day?.[1],first:!!first,price:price&&[price[1],Number(price[2])]};
    return plan;
  }
  function jointCount(db,rows,plan,f){
    const {weekday,negative,first,price}=plan.joint;
    const matches=d=>!weekday||(plan.joint.days.some(weekday=>weekday==='weekend'?d>=6:weekday==='weekday'?d<=5:d===weekdays.indexOf(weekday)+1)!==negative);
    const accept=[0,1,2,3].map(k=>f.predicate([0,0,0,0,0,k&1,0,k>>1]));
    const total=counts=>counts.reduce((v,n,i)=>v+(accept[i]?n:0),0);
    let v=0;
    for(const row of rows){
      const i=db.facts.indexOf(row);
      if(f.hours){
        const cells=atob(db.weekHours[i]),[start,end]=f.hours;
        for(let h=0;h<cells.length;h++){
          const hour=h%24;
          if(matches(1+Math.floor(h/24))&&(start<end?hour>=start&&hour<end:hour>=start||hour<end))
            v+=cells.charCodeAt(h);
        }
      }else if(price){
        const [op,k]=price;
        if(!Number.isSafeInteger(k))reject('Use a whole-rupee cutoff.');
        const hist=atob(db.joint[i]);
        let code=0;
        for(let j=0;j<hist.length;){
          let byte,shift=1;
          do{
            byte=hist.charCodeAt(j++);
            code+=(byte&127)*shift;
            shift*=128;
          }while(byte&128);
          if(!matches(1+Math.floor(code/8)%7)||!accept[(code>>1)&3])continue;
          const amount=Math.floor(code/56);
          const equal=amount===k&&Boolean(code&1),less=amount<k;
          if(({lt:less,le:less||equal,eq:equal,gt:!less&&!equal,ge:!less})[op])v++;
        }
      }else for(const [d,n,l,r,b,a] of db.daily[i]){
        if(plan.joint.union)v+=matches(d)?n:total([n-l-r+b,l-b,r-b,b]);
        else if(matches(d))v+=first?a:total([n-l-r+b,l-b,r-b,b]);
      }
    }
    if(plan.metric==='gmv'){
      const [op,k]=price;
      const subset=db.bands.filter(([c,w,b,l,min,end])=>l&&rows.some(r=>r[0]===c&&r[1]===w&&r[2]===b)&&
        ({gt:min>k,ge:min>=k,lt:end<=k,le:end<=k})[op]);
      if(sum(subset,6)!==v)reject('This cutoff splits a protected price band. Ask for an order count instead.');
      v=sum(subset,7);
    }
    const label=[f.hours&&f.hours.join('–')+' h IST',plan.joint.union&&'Calendar OR outcome',first&&'First observed delivery per customer across all 16 weeks (not lifetime)',
      price&&'GMV '+symbol(price[0])+'₹'+price[1],weekday&&((negative?'excluding ':'')+weekday+' · IST')].filter(Boolean).join(' · ');
    return {value:v,scope:[describe(db,f),label].filter(Boolean).join(' · ')};
  }
  function clockPlan(input){
    if(!/\d:\d/.test(input))return null;
    const span=/\b(?:(?:from|between) )?(\d{1,2}):(\d{2})\s*(am|pm)?\s*(?:to|until|and|through|[-–])\s*(\d{1,2}):(\d{2})\s*(am|pm)?\b/i.exec(input);
    if(!span||!!span[3]!==!!span[6])reject('Specify both clock boundaries in HH:MM IST, using the same clock format.');
    function minute(h,m,tag){
      if(+m>59||+h>23||tag&&(+h<1||+h>12))reject('Invalid time. Use hours 00–23 and minutes 00–59.');
      return 60*(tag?+h%12+(tag==='pm'?12:0):+h)+ +m;
    }
    const start=minute(...span.slice(1,4)),end=minute(...span.slice(4,7));
    if(start===end)reject('Use two distinct times.');
    const rest=input.replace(span[0],' ').replace(/\bist\b/g,' ').replace(/\b(?:did|does) (\w+) (?:get|receive|record|see|have)\b/g,'in $1');
    if(/\d:\d/.test(rest))reject('Use one time range.');
    const plan=compile(rest);
    if(plan.metric!=='orders'||plan.part||plan.root.hours||plan.root.targets.length||
       plan.root.tokens.some(t=>!['late','refunded','ontime','and','or','not'].includes(t)))
      reject('Minute windows support delivered counts by city, week, period, assignment, lateness and refund status.');
    const fmt=n=>String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');
    plan.clock={start,end,label:fmt(start)+'–'+fmt(end)};
    return plan;
  }
  // Bind business concepts before token normalization. Each role consumes only
  // its own words. Unknown modifiers stay in the scope for compiler validation.
  const roles={
    basket:[
      [/\b(?:average|mean) (night |overnight |daytime |day )?(?:basket|checkout|order|cart|ticket|purchase|transaction) worth\b/g,'$1aov']
    ],
    rank:[
      [/\b(?:earned|generated|posted|recorded|produced|made|yielded|delivered) (?:the )?(least|most|smallest|largest|lowest|highest) (?=(?:unit |per.order )?(?:profit|contribution|margin|earnings|gmv|revenue)\b)/g,
        (_,v)=>/least|smallest|lowest/.test(v)?'lowest ':'highest '],
      [/\b(?:per.order|unit) (?:contribution(?: margin)?|profit|earnings)\b/g,'margin per order']
    ],
    threshold:[
      [/\b(?:cleared|clearing|surpassed|surpassing|topped|went (?:past|above)|were priced higher than) (?=₹|rs\.?\s*\d|inr\s*\d)/g,'were worth more than '],
      [/\b(?:came in below|came in under) (?=₹|rs\.?\s*\d|inr\s*\d)/g,'were worth less than ']
    ],
    policy:[
      [/\b(?:give|gave|offer|offered|extend) (everyone|everybody|all (?:users|buyers|customers)) free (?:night )?delivery\b/g,'everyone gets free delivery'],
      [/\b(?:waive|waiving|waived|remove|drop) (?:the )?(?:delivery )?(?:fee|fees|charge|charges) for (?:everyone|everybody|all(?: users| customers| buyers)?)\b/g,'everyone gets free delivery'],
      [/\b(?:make|making|made) (?:night )?(?:delivery|deliveries) free for (?:everyone|everybody|all)\b/g,'everyone gets free delivery'],
      [/\b(?:plan for|prepare for|budget for|allow for|brace for|be planning for|be expecting)\b/g,'expect']
    ]
  };
  function interpretBusiness(input){
    let text=input.toLowerCase().replace(/\s+/g,' ').trim();
    // Bind the denominator explicitly. Leave every qualifier for the scope parser.
    text=text.replace(/\b(?:what|which) (?:share|fraction|proportion|percentage|percent) of (?:the )?((?:(?:night|day|overnight|daytime) )?)(?:gross )?gmv\b([^?!]*?)\b(?:went (?:to|towards)|was returned (?:in|as)|came back (?:in|as)|ended up (?:in|as)) refunds?\b/g,'$1refund rate $2')
      .replace(/\b(?:what|how much) (?:did|does) (?:an? |the )?((?:average|mean) (?:(?:night|day|overnight|daytime) )?(?:basket|ticket|purchase|order)) set (?:us|buyers|shoppers|customers|people|them) back\b/g,'$1 value');
    for(const [role,rules] of Object.entries(roles)){
      if(role==='policy'&&!/\b(?:expect|plan|planning|project|estimate|forecast|predict|budget|anticipate|prepare|allow|brace|expecting)\b/.test(text))continue;
      for(const [pattern,value] of rules){
        const next=text.replace(pattern,value);
        text=next;
      }
    }
    if(/\b(?:tips?|gratuities|gratuity|tipping)\b/.test(text))
      reject('Tips are not recorded. Delivery fees and rider costs are separate measures.');
    if(/\b(?:subscribers?|subscription|membership|premium users|members only)\b/.test(text))
      reject('Subscriber status is unavailable. You can compare experiment groups or repeat buyers.');
    if(/\b(?:contained|contain|containing|included|including|with)\s+(?:fresh )?(?:milk|bread|eggs|groceries|fruit|dairy)\b|\b(?:sku|product category|line items)\b/.test(text))
      reject('Order totals are available, but the dataset has no basket contents or product categories.');
    if(/\b(?:permanent(?:ly)?|lasting|long.term|after withdrawal)\b/.test(text)&&/\b(?:retention|habit|retained|loyalty)\b/.test(text))
      reject('The eight-week fee test cannot establish lasting retention after withdrawal. Both groups had night access and the offer was still running.');
    const typical=/\b(?:typical|usual|standard) ((?:(?:night|day|overnight|daytime) )?)(?:checkout|transaction|purchase|order|cart) (?:size|amount|value|spend|worth)\b/;
    if(typical.test(text)&&!/\b(?:average|median|mean|percentile)\b/.test(text)){
      const band=typical.exec(text)[1];
      return {text,measures:[
        ['aov','Mean basket',text.replace(typical,band+'aov')],
        ['quantile','Median basket',text.replace(typical,band+'median order value')]
      ]};
    }
    const refund=/\b(?:did we |was |were |did customers )?(?:give back|pay back|send back|hand back|return|receive|given back|paid back|returned|reimbursed|refunded)(?: (?:as|in|through|via) refunds?)?\b/;
    if(!/\b(?:percentage|percent|share|fraction|rate)\b/.test(text)&&/\bhow much of\b/.test(text)&&/\b(?:gmv|gross sales|gross merchandise value)\b/.test(text)&&refund.test(text)&&/\b(?:refunds?|refunded|reimbursed)\b/.test(text)){
      const scope=text.replace(/\bhow much of (?:the )?/,'').replace(/\b(?:gross merchandise value|gmv|gross sales)\b/,'').replace(refund,'').trim();
      return {text,measures:[['refundsum','Refunded GMV','refund amount '+scope],['refundrate','Share of GMV','refund rate '+scope]]};
    }
    return {text};
  }
  function pairedAnswer(db,frame){
    const answers=frame.measures.map(([metric,label,question])=>{
      const result=run(db,question,true);
      if(metric==='quantile'&&!result.ok&&result.text.includes('At least 20 orders'))
        return {metric,label,result:{text:'Unavailable for this selection. Try one week or the full launch period.',value:null}};
      if(!result.ok||result.metric!==metric||result.rows.length!==1||result.rows[0].label)
        reject('Specify one measure and a single scope. Available measures: '+frame.measures.map(x=>x[1]).join(' or ')+'.');
      return {metric,label,result};
    });
    const first=answers[0].result;
    return {...first,text:answers.map(({label,result})=>label+' · '+result.text).join('\n'),
      detail:'Selection · '+first.rows[0].scope,
      measures:answers.map(({metric,result})=>({metric,value:result.value}))};
  }
  function run(db,input,compiled=false){
    try{
      if(typeof input!=='string'||input.length>360)reject('Use one short question.');
      if(/\b(?:upi|wallets?|payment methods?|students?|gender|women|men|pet food|skus?|item counts?|items? (?:in|per|on)|product categories)\b/i.test(input))
        reject('Payment methods, demographics and basket contents are unavailable. Try order value, city, week or experiment group.');
      if(/\b(?:back into|back to|into)\b.*\bpockets?\b/i.test(input)&&!/\brefunds?\b/i.test(input))
        reject('Do you mean refunds or discounts? For refunds as a share of gross sales, ask for refund rate with the same city and week.');
      if(!compiled){
        const frame=interpretBusiness(input);
        if(frame.measures)return pairedAnswer(db,frame);
        input=frame.text;
      }
      const nearest=/\b(?:came |comes |is )?(?:closest|nearest) to break(?:ing)?[ -]even per (?:order|delivery)\b/i;
      const distance=nearest.test(input);
      input=paraphrase(distance?input.replace(nearest,'highest margin per order').replace(/including (?:fixed )?store (?:overhead|costs?)/i,''):input);
      const info=summary(db,input);
      if(info?.text)return info;
      if(/\b(?:nagpur|delhi|pune|chennai|kolkata|jaipur|noida|goa|ahmedabad|lucknow)\b/.test(input))
        reject('This dataset covers Bengaluru, Mumbai, Gurugram and Hyderabad only. Choose a covered city.');
      if(/\b(?:age|aged|years? old|demographics?)\b/.test(input))reject('The dataset has no customer or rider ages. Try filtering by city, week or assignment.');
      if(/\b(?:cancelled|canceled|cancellations?)\b/.test(input))reject('The dashboard includes delivered orders only. Cancellations are excluded during cleaning.');
      if(/\b(?:guarantee|definitely|certainly|guaranteed)\b/.test(input)&&/\b(?:waiver|fee|free delivery)\b/.test(input))
        reject('The test cannot guarantee future buyer growth. The night conversion difference was statistically inconclusive.');
      if(/\b(?:ascending|lowest|low to high)\b/.test(input)&&/\b(?:descending|highest|high to low)\b/.test(input))
        reject('Choose one sort direction.');
      const clock=clockPlan(input);
      const normalized=clock?'':normalize(input);
      if(/(?:₹|rs\.?|inr|worth|cost)\s*-\s*\d/i.test(input))reject('Use a non-negative order value.');
      const numeric=clock||jointPlan(normalized)||numericPlan(normalized);
      const populationResult=!numeric&&population(db,normalized);
      if(populationResult)return populationResult;
      const pair=!numeric&&operands(input);
      if(pair){
        const metric=pair.plans[0].metric;
        const rows=pair.plans.map(plan=>({label:describe(db,plan.root,true),...compute(db,plan,plan.root)}));
        const value=pair.gap?rows[0].value-rows[1].value:rows[0].value;
        const delta=['refundrate','repeatrate'].includes(metric)?num(value,2)+' pp':format(value,metric);
        return {ok:true,metric,rows,value,text:(pair.gap?'First minus second = '+delta+'\n':'')+
          rows.map(r=>r.label+' · '+format(r.value,metric)).join('\n'),
          detail:metricNames[metric]+' · '+rows.map(r=>r.scope).join(' vs ')};
      }
      const plan=numeric||compile(input),{root,split,metric,ranking,difference}=plan;
      let keys=[null];
      if(split){
        const {lo,hi,sites}=filter(root);
        keys=root[split].length&&split!=='weeks'||plan.versus?root[split]:({cities:sites,arms:[0,1],periods:[0,1],
          weeks:Array.from({length:hi-lo+1},(_,i)=>[lo+i,lo+i])})[split];
      }
      let rows=keys.map(k=>{
        const f=split&&!plan.distribution?{...root,[split]:[k]}:root;
        const target=plan.distribution?{...plan,part:{...plan.part,[split]:[k]}}:plan;
        let label=split==='weeks'?'W'+k.join('–').replace(/^(\d+)–\1$/,'$1'):split?({cities:db.cities,arms,periods:period})[split][k]:'';
        return {label,...compute(db,target,f)};
      });
      if(ranking){
        if(rows.length<2)reject('Rank at least two groups. Remove the single-group filter.');
        if(['best','worst'].includes(ranking)&&metric==='percent'&&plan.part.tokens.length!==1)reject('Specify highest or lowest for this comparison.');
        const lowGood=metric==='refundrate'||metric==='avgtime'||plan.part?.tokens.some(x=>['late','refunded'].includes(x));
        const low=ranking==='lowest'||ranking==='worst'&&!lowGood||ranking==='best'&&lowGood;
        rows.sort((a,b)=>distance?Math.abs(a.value)-Math.abs(b.value):(a.value-b.value)*(low?1:-1));
      }
      const line=r=>(r.label?r.label+' · ':'')+format(r.value,metric)+(r.ratio?' ('+r.ratio.map(x=>num(x)).join(' / ')+')':'');
      let result=rows.map(line).join('\n'),value=rows[0].value;
      if(difference){
        value=rows[0].value-rows[1].value;
        const diff=['repeatrate','refundrate','percent'].includes(metric)?num(value,2)+' pp':format(value,metric);
        result=rows[0].label+' minus '+rows[1].label+' = '+diff+'\n'+result;
      }
      return {ok:true,metric,value,rows,text:result,detail:(plan.numeric?.buyers&&metric==='percent'?'Active buyer share':metricNames[metric])+' · '+rows[0].scope+(rows.length>1?' (first row)':'')};
    }catch(e){
      if(!(e instanceof RangeError))throw e;
      const q=input.toLowerCase();
      const city=cities.find(c=>q.includes(c))||'';
      const when=q.match(/\b(?:night|day)\b/)?.[0]||'';
      const week=q.match(/\bweek (?:[1-9]|1[0-6])\b/)?.[0]||'';
      const key=/refund.*gmv|gmv.*refund/.test(q)?'Net GMV':/late|promise|sla/.test(q)?'How many late orders':/buyer|customer/.test(q)?'How many distinct buyers':/aov|basket/.test(q)?'Average order value':'How many orders';
      const suggestion=[key,when&&'at '+when,city&&'in '+city,week&&'in '+week].filter(Boolean).join(' ')+'?';
      const message=(/\bbuyers?\b|\bcustomers?\b/.test(q)&&e.message.includes('refund rate')&&!e.message.startsWith('Do you mean')?
        'Specify the buyer group first, then the purchase count. For example, what share of Mumbai night buyers ordered exactly twice?':e.message).replace(/“(lt|le|eq|ge|gt)”/g,(_,op)=>'the comparison '+symbol(op));
      const keep=/[₹\d]|\b(?:excluding|outside|except|and|or|exactly|between|without)\b/.test(q);
      const friendly=message.replace(/^Could not place “([^”]+)”.*$/,'I could not interpret “$1”. Keep your filters and try a measure such as order count, AOV or refund rate.');
      return {ok:false,text:friendly,suggestion:keep?input:suggestion,detail:keep?'Edit the original question to keep your filters.':'A simpler question may omit some filters. Check before running or open Streamlit for additional detail.'};
    }
  }
  // A follow-up is a patch on one previous, explicit selection. Require
  // the whole turn to parse and never guess an operand for a comparison.
  function resolve(previous,input){
    if(!previous||typeof input!=='string'||input.length>300)return input;
    let shift=1;
    const text=input.toLowerCase().trim().replace(/[?!\.]+$/,'')
      .replace(/\b(?:go|move|step|jump|shift|roll) (back|forward|ahead) (\d+|[a-z]+) weeks\b/g,'$2 weeks $1')
      .replace(/\b(\d+|[a-z]+) weeks (earlier|later|ahead|back|forward|after|before)\b/g,(full,n,dir)=>{
        const value=/^\d+$/.test(n)?Number(n):numbers.indexOf(n);
        if(value<1)return full;
        shift=value;
        return /earlier|back|before/.test(dir)?'previous week':'next week';
      })
      .replace(/^(?:and |now |please )+/,'')
      .replace(/\b(?:the )?week (after|before) (?:that|it|this)\b/g,(_,d)=>d==='after'?'next week':'previous week')
      .replace(/^(?:(?:please )?(?:do|show|repeat|run|use|give me) (?:that|it|the same|that again|the same thing)|same thing|same numbers?) (?:but )?(?:for |in )?(?:the )?/,'')
      .replace(/\b(?:the )?(next|previous|following) week\b/g,'$1 week')
      .replace(/\b(?:go|move|step) (back|forward|ahead) (?:a|one|1) week\b/g,(_,d)=>d==='back'?'previous week':'next week')
      .replace(/\b(?:same|keep the same) (?:city|week|group|arm|metric|period|filters),? (?:but |and )?/g,'')
      .replace(/\b(?:switch|change|move) (?:it |that )?to /g,'')
      .replace(/^(?:and |now |what about |how about |same (?:thing )?(?:but |for )?|switch to |instead use |make (?:it|that) )/,'')
      .replace(/ instead$/,'').replace(/\b(?:wk|w)\s*(\d+)\b/g,'week $1')
      .replace(/,?\s*(?:keeping|keep|using|use|with) (?:the )?same (?:arm|group|filters|city|period|metric|segment)\b/g,'')
      .replace(/\b(?:one|1|a) week (earlier|later|back|ahead)\b/g,(_,d)=>/earlier|back/.test(d)?'previous week':'next week')
      .replace(/\bweek (prior|earlier|later)\b/g,(_,d)=>d==='later'?'next week':'previous week');
    const slots=[
      ['city',/\b(?:mumbai|bombay|bengaluru|bangalore|gurugram|gurgaon|hyderabad)\b/gi],
      ['week',/\b(?:weeks? \d+(?: (?:to|through) \d+)?|since launch|post launch|last week|first week|week before|next week|previous week|following week)\b/gi],
      ['period',/\b(?:daytime|day|nighttime|night|overnight)\b/gi],
      ['arm',/\b(?:free delivery group|control group|treatment group|control|treatment)\b/gi],
      ['metric',/\b(?:net gmv|gmv|aov|average order value|margin per order|refund rate|repeat rate|orders)\b/gi]
    ];
    // A self-contained multi-slot query starts a fresh conversation.
    const follow=/^(?:and |now |what about |how about |same |switch to |instead |make )/i.test(input.trim());
    const edits=[];
    let rest=text;
    for(const [key,pattern] of slots){
      const found=rest.match(pattern)||[];
      if(found.length>1)return input;
      if(found.length){edits.push([key,pattern,found[0]]);rest=rest.replace(pattern,' ');}
    }
    if(!edits.length||rest.replace(/\b(?:for|the|and|in|at|during|please)\b|[\s,]/g,''))return input;
    if(!follow&&edits.length>1&&edits.some(([key])=>key==='metric'))return input;
    const ambiguous=()=>{throw new RangeError('Please restate the measure, city and week for this comparison.');};
    let question=previous.trim().replace(/[?.!]+$/,'');
    if(/\b(?:versus|vs|compare|excluding|except|outside|or|both|between|by city|by week|each|which|rank|before launch|pre.launch)\b/i.test(question))ambiguous();
    for(let [key,pattern,value] of edits){
      const matches=question.match(pattern)||[];
      if(matches.length>1)ambiguous();
      if(key==='week'&&/^(?:previous|next|following) week$|^week before$/.test(value)){
        const w=/^week (\d+)$/i.exec(matches[0]||'');
        if(!w)ambiguous();
        const n=+w[1]+(/next|following/.test(value)?shift:-shift);
        if(n<1||n>16)throw new RangeError('That week falls outside weeks 1–16.');
        value='week '+n;
      }
      if(key==='metric'){
        if(!matches.length||/\b(?:percent|share|fraction|buyers|users|customers|discount|late|refunded|per|how many|count|distinct)\b/i.test(question))ambiguous();
      }
      if(key==='arm'&&/\bfree delivery\b(?! group)/i.test(question))ambiguous();
      if(key==='week'&&!matches.length&&/\b(?:w\d+|weeks?|launch)\b/i.test(question))ambiguous();
      question=matches.length?question.replace(pattern,value):question+' '+value;
    }
    return question;
  }
  function turn(db,input,previous){
    try{
      const question=resolve(previous,input);
      const reply=run(db,question);
      if(!reply.ok){
        // Keep input intact. A proposed rewrite always needs explicit review.
        try{
          const direct=grounded(db,question);
          const options=salesChoices(question).map(q=>grounded(db,q)).filter(Boolean);
          const phrase=direct||options.length?'':modelPhrase(question);
          if(direct||options.length||phrase){
            const text=options.length?'Does sales mean gross GMV or net GMV after refunds?':
              direct?'Does this capture your question?':'Please confirm the measure you want.';
            const detail=options.length?options.join(' · '):direct||'State the metric explicitly. Keep the original scope.';
            return {...reply,question,direct,options,phrase,suggestion:question,text,detail};
          }
        }catch{/* Keep the original diagnostic when a second pass is unsafe. */}
      }
      return {...reply,question};
    }catch(e){
      if(!(e instanceof RangeError))throw e;
      return {ok:false,text:e.message,detail:'No filters changed.',question:input};
    }
  }
  const schema={
    metric:['orders','gmv','net gmv','aov','margin per order','refund rate','repeat rate','on time rate'],
    city:['Bengaluru','Mumbai','Hyderabad','Gurugram'],period:['night','day'],
    arm:['control','treatment'],week:Array.from({length:16},(_,i)=>i+1),
    by:['city','week','group'],outcome:['late','refunded','late or refunded','late and refunded']
  };
  function proposal(db,p){
    if(!p||typeof p!=='object'||Array.isArray(p)||!Object.hasOwn(p,'metric')||
       Object.entries(p).some(([k,v])=>!Object.hasOwn(schema,k)||!schema[k].includes(v))||
       (p.outcome&&p.metric!=='orders')||(p.by&&p[p.by==='group'?'arm':p.by]))return null;
    const query=[p.metric==='orders'?'count':null,p.city,p.arm,p.outcome,p.period,p.metric,
      p.week&&'in week '+p.week,p.by&&'by '+p.by].filter(Boolean).join(' ');
    return run(db,query).ok?query:null;
  }
  // Keep explicit scope authoritative even when a generator supplies a
  // syntactically valid but conflicting plan. Only infer an unresolved metric.
  function salesChoices(input){
    const t=normalize(input);
    if(!/\bsales\b/.test(t)||/\b(?:gmv|netgmv|aov|margin|average|per|rate|growth|change|refunds?|refunded|before|after)\b/.test(t))return [];
    return ['gmv','net gmv'].map(metric=>input.replace(/\bsales(?: figure| value| amount)?\b/i,metric));
  }
  function draftText(input){
    return normalize(paraphrase(input)).replace(/\bmidnight\b/g,'night')
      .replace(/\btypical (?:shopping )?(?:basket|cart|ticket)(?: size| value)?\b/g,'aov');
  }
  // Remove only recognized slots. Unconsumed words can carry restrictions.
  function residual(t){
    return t.replace(/\bweek \d+\b/g,' ')
      .replace(/\b(?:by|each|across|per) (?:city|cities|week|group)s?\b/g,' ')
      .replace(/\b(?:bengaluru|mumbai|hyderabad|gurugram|treatment|control|night|day|what|was|is|are|were|did|does|the|a|an|in|for|during|at|please|show|tell|me|give|break down|calculate|find)\b/g,' ')
      .replace(/\s+/g,' ').trim();
  }
  function modelPhrase(input){
    const phrase=residual(draftText(input));
    const words=phrase.split(' ');
    if(words.length<2||words.length>10||!words.every(w=>
      /^(?:average|order|basket|size|mean|purchase|amount|per|spend|ticket|transaction|gross|value|of|merchandise|total|orders|volume|profit|unit|margin|contribution|delivery|earnings|on|each|repeat|rate|buyer|customer|returning|percentage|buying|shopper)$/.test(w)))return '';
    return phrase;
  }
  function supportedMetric(phrase,metric){
    const matches=[
      ['aov',/\b(?:mean|average)\b/,/\b(?:order|basket|purchase|transaction|ticket)\b/],
      ['gmv',/\b(?:gross|total)\b/,/\b(?:value|amount)\b/],
      ['margin per order',/\b(?:margin|profit|contribution|earnings)\b/,/\b(?:per|unit|each)\b/],
      ['repeat rate',/\b(?:returning|repeat)\b/,/\b(?:rate|percentage)\b/]
    ].filter(([,a,b])=>a.test(phrase)&&b.test(phrase));
    return matches.length===1&&matches[0][0]===metric&&!/\b(?:average|mean)\b.*\b(?:total|gross|margin|profit|repeat)\b/.test(phrase);
  }
  function grounded(db,input,model){
    try{
      if(/\bsales\b/.test(normalize(input)))return null;
      if(model!==undefined&&!proposal(db,model))return null;
      const t=draftText(input);
      if(/\b(?:outside|except|excluding|not|without|vs|versus|before|after|between|last|first|previous|median|weeks|percent|rs|gt|lt|ge|le|prelaunch|fullperiod|weekend|weekday|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b/.test(t))return null;
      const p={};
      for(const field of ['city','arm','period']){
        const hits=schema[field].filter(v=>t.split(' ').includes(v.toLowerCase()));
        if(hits.length>1)return null;
        if(hits.length)p[field]=hits[0];
      }
      const week=/\bweek (\d+)\b/.exec(t);
      if(week)p.week=Number(week[1]);
      if(/\d/.test(t.replace(/\bweek \d+\b/,'')))return null;
      const by=[...t.matchAll(/\b(?:by|each|across|per) (city|cities|week|group)s?\b/g)];
      if(by.length>1)return null;
      if(by.length)p.by=by[0][1]==='cities'?'city':by[0][1];
      const metrics=[
        ['aov',/\baov\b|\b(?:average|mean) (?:(?:night|day) )?(?:basket|cart|order|ticket)s? (?:cost|worth|spend|value|size)\b/],
        ['gmv',/\bgmv\b/],['net gmv',/\bnetgmv\b/],
        ['margin per order',/\b(?:margin|profit) per (?:order|delivery)\b/],
        ['repeat rate',/\brepeatrate\b/],['refund rate',/\brefundrate\b/],['on time rate',/\bontime rate\b/],
        ['orders',/\b(?:count|how many|number of)\b.*\borders\b/]
      ].filter(([,re])=>re.test(t));
      if(metrics.length>1)return null;
      if(metrics.length){
        const remaining=residual(t.replace(metrics[0][1],m=>metrics[0][0]==='orders'?
          m.replace(/\b(?:count|how many|number of|orders)\b/g,' '):' '));
        const extra=metrics[0][0]==='orders'?remaining
          .replace(/\b(?:reached buyers|late|refunded|arrived|placed|delivered|that|and|or)\b/g,'').trim():remaining;
        if(extra)return null;
      }else if(!model||!supportedMetric(modelPhrase(input),model.metric))return null;
      p.metric=metrics[0]?.[0]||model?.metric;
      const outcomes=t.match(/\b(?:late|refunded)\b/g)||[];
      if(outcomes.length>1&&!/\b(late (?:or|and) refunded|refunded (?:or|and) late)\b/.test(t))return null;
      if(outcomes.length)p.outcome=outcomes.length===1?outcomes[0]:/\bor\b/.test(t)?'late or refunded':'late and refunded';
      return proposal(db,p);
    }catch{return null}
  }
  return {run,normalize,compile,resolve,turn,schema,proposal,grounded,salesChoices,modelPhrase};
})();
if(typeof module!=='undefined')module.exports=NightOwl;
