# Worker 6 | Cost of raising an exception

Read CLAUDE.md and the target profile. No nightly query (network excluded). The profile's 34.61 M is the sum of initial throws on 835 Markdown SubPattern exits, excluding resumes. The first occurrence was measured separately. Shortening the native stack cut whole-process Ir by 0.60% on slugs and 1.87% on Markdown. The instruction counts do not measure elapsed time.

## Measurement

Callgrind 3.28.1 user instruction references (Ir). One process per kind, one call per (route, N), in table order. Raw intervals include loop, dispatch, successful operations and empty-range setup. Net subtracts N=0, later estimates difference adjacent intervals. Only local N=1 is the first nonempty call of its process. 1/3/10 counts extra Python callees including the leaf. The finally and with routes wrap a leaf call. When a runtime protocol consumes the error, extra Python callers stay live. The sequence's Python __getitem__ subscripts an empty list. No assumption of identical bytecode or identical loop costs.

### CPython 3.15.2

The series driver runs the probe source with a sys.getrecursionlimit marker before each measurement and one at the end. The interval between markers includes the driver loop step. Specialization, first-use costs and allocation state affect small N. The first net column includes those effects.

|operation|route|N=0|1|10|1,000|10,000|first net|(10−1)/9|last 9,000 mean|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|list|local|2699|6257|28031|2406314|24679529|3558|2419|2475|
|list|1|2131|6647|40924|3799334|38609469|4516|3809|3868|
|list|3|2131|9974|69417|6621435|66829469|7843|6605|6690|
|list|10|2131|18499|162981|16061334|161229570|16368|16054|16130|
|list|finally|2131|7372|50599|4800334|48619469|5241|4803|4869|
|list|with|2131|8918|60089|5697334|57589269|6787|5686|5766|
|dict|local|2699|6664|30414|2637395|26990137|3965|2639|2706|
|dict|1|2131|7016|42927|3992415|40540077|4885|3990|4061|
|dict|3|2131|10169|71367|6814415|68760077|8038|6800|6883|
|dict|10|2131|18694|164931|16254415|163160077|16563|16249|16323|
|dict|finally|2131|7567|52549|4993415|50550077|5436|4998|5062|
|dict|with|2131|9113|61938|5890415|59519877|6982|5869|5959|
|attribute|local|2699|9502|55664|5121114|51827929|6803|5129|5190|
|attribute|1|2131|9516|67514|6430134|64917869|7385|6444|6499|
|attribute|3|2131|12601|95687|9252435|93137869|10470|9232|9321|
|attribute|10|2131|21126|189251|18692134|187538170|18995|18681|18761|
|attribute|finally|2131|9999|76869|7431134|74927869|7868|7430|7500|
|attribute|with|2131|11545|86562|8328134|83897669|9414|8335|8397|
|next|local|2699|7564|35664|3129395|31910137|4865|3122|3198|
|next|1|2131|7792|47237|4390415|44520077|5661|4383|4459|
|next|3|2131|10567|75347|7212415|72740077|8436|7198|7281|
|next|10|2131|19092|168911|16652415|167140077|16961|16647|16721|
|next|finally|2131|7965|56529|5391415|54530077|5834|5396|5460|
|next|with|2131|9511|65918|6288415|63499877|7380|6267|6357|
|raise|local|2699|7478|35527|3132395|31940137|4779|3117|3201|
|raise|1|2131|7687|46610|4344415|44060077|5556|4325|4413|
|raise|3|2131|10521|74887|7166415|72280077|8390|7152|7235|
|raise|10|2131|19046|168451|16606415|166680077|16915|16601|16675|
|raise|finally|2131|7919|56069|5345415|54070077|5788|5350|5414|
|raise|with|2131|9465|65458|6242415|63039877|7334|6221|6311|
|sequence|local|2699|7421|37430|3410568|34719705|4722|3334|3479|
|sequence|1|2131|7234|43695|4071416|41329372|5103|4051|4140|
|sequence|3|2131|8316|54974|5202081|52639395|6185|5184|5271|
|sequence|10|2131|10737|87948|8583081|86449294|8606|8579|8652|
|sequence|finally|2131|6538|44497|4205081|42669372|4407|4218|4274|
|sequence|with|2131|8095|53411|5061182|51229094|5964|5035|5130|
|getattr|local|2699|5446|17482|1435162|14969904|2747|1337|1504|
|getattr|1|2131|5292|21573|1838162|18999824|3161|1809|1907|
|getattr|3|2131|6085|32664|2969162|30309824|3954|2953|3038|
|getattr|10|2131|8506|65638|6350162|64119824|6375|6348|6419|
|getattr|finally|2131|4307|22086|1972162|20339824|2176|1975|2041|
|getattr|with|2131|5864|31101|2828162|28899624|3733|2804|2897|
|hasattr|local|2699|5613|18158|1498162|15599904|2914|1394|1567|
|hasattr|1|2131|5459|22249|1901162|19629824|3328|1866|1970|
|hasattr|3|2131|6148|33294|3032162|30939824|4017|3016|3101|
|hasattr|10|2131|8569|66268|6413162|64749824|6438|6411|6482|
|hasattr|finally|2131|4370|22716|2035162|20969824|2239|2038|2104|
|hasattr|with|2131|5927|31731|2891162|29529624|3796|2867|2960|
|get|local|2699|5402|17327|1428162|14899904|2703|1325|1497|
|get|1|2131|5398|21617|1831162|18929824|3267|1802|1900|
|get|3|2131|6078|32594|2962162|30239824|3947|2946|3031|
|get|10|2131|8499|65568|6343162|64049824|6368|6341|6412|
|get|finally|2131|4300|22016|1965162|20269824|2169|1968|2034|
|get|with|2131|5857|31028|2821162|28829624|3726|2797|2890|

### The first throw of the process

The supplied empty binary build/worker5-profile/tagged/nothing-prof ran 35,573,802 Ir, with 11 throws before termination. The probe's first requested exception therefore needs to be distinguished from startup. Dumps immediately before __cxa_throw and __cxa_begin_catch show the following path through module_getattr and raise_attribute_error, caught by getattr_site and rethrown. The interval ends on entry to the first catch, excluding the allocator, creation and later rethrow.

|occurrence|interval|__cxa_throw inclusive|_Unwind_RaiseException inclusive|_Unwind_Resume inclusive|lazy binding inclusive|pthread_once slow|
|---|---:|---:|---:|---:|---:|---:|
|first|91212|45493|45430|43915|2464|84|
|second|88648|44531|44468|43915|0|0|
|third|88648|44531|44468|43915|0|0|

The extra 2,564 includes _dl_runtime_resolve_xsave via _Unwind_RaiseException (870), raise_attribute_error (845) and getattr_site (749). LD_DEBUG=bindings on the empty program shows the executable binding __gxx_personality_v0, _Unwind_Resume and __cxa_begin_catch in that order. The throw and allocator entries resolve before the interval. Disassembly of /usr/lib64/libgcc_s.so.1 at 0x1e8a0 shows pthread_once calling 0x1ba00, 19 Ir setting 17 DWARF register sizes to eight. No module initialization is charged to those extra Ir. Prebinding would move work to startup.

Of the first interval, 19 _Unwind_Find_FDE calls cost 7,024 inclusive, 38 _dl_find_object calls 1,699, dl_iterate_phdr zero. The 13 personality calls cost 54,718 inclusive, with 33,556 self in libstdc++ 0x1eb60 (the encoded value reader). This path scans a much larger call-site table than many of the microbenchmarks. The unwinder looks up frame descriptions and the personality separately reads call-site data.

### Checks before implementation

The CPython runs of the generated behavior probes printed 2,181 lines (edges) and 201 (weak reference hashes). All 54 CPython series completed. Baseline builds requested through wbuild, waiting on the shared slot.

### CPython function detail for local N=1

Self Ir only. Create/set groups BaseException_vectorcall, BaseException_new, AttributeError_init and _PyErr_SetObject. Format is PyErr_Format. The tail-called error opcode includes inlined traceback work. The next columns are exception_unwind, get_exception_handler, CHECK_EXC_MATCH with PyErr_GivenExceptionMatches, POP_EXCEPT, and tb_dealloc with frame_dealloc. These are selected symbols. Inlined operations have no separate count. Recursive tail calls make inclusive totals unreliable here.

|case|create/set|format|error|unwind|find handler|match|pop|tb/frame dealloc|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|list|171|0|240|117|141|206|38|107|
|dict|140|0|240|117|179|289|38|107|
|attribute|88|151|240|106|226|542|39|107|
|next|109|0|240|98|273|440|39|107|
|raise|112|0|240|98|320|518|38|107|
|sequence|171|0|240|68|18|45|0|223|
|getattr|0|0|0|0|0|0|0|0|
|hasattr|0|0|0|0|0|0|0|0|
|get|0|0|0|0|0|0|0|0|

A control with LD_BIND_NOW=1 made the first and next intervals 88,736 and 88,648, leaving 88 extra Ir. Whole empty program 35,796,069, up 222,267. No binding flag change.

The Python code in an old-style sequence can see the IndexError in its own handler and finally. The behavior probe prints its traceback while still inside __getitem__. Skipping its throw would discard those effects. A traceback takes a frame object and the departing frame's slots in detail::frame_ends. Its line is already just an int in make_entry. The order in docs/l2.md sections 5 and 8 makes deferring that transfer unsafe.

### First operation in fresh probes

Each row here starts a separate probe-before process (route 0, N=1). Counts from the f_measure symbol include empty loop setup. Search includes initial context setup, personality walk and the rest of the RaiseException driver. The cleanup helper entered from that driver plus install-context helpers is separated. Resume counts include subsequent phase-2 invocations. Rethrows included in those phase columns. The final column gives inclusive _Unwind_Resume calls by landing pad owner. The inline cleanup instructions belong to that owner. The symbol does both normal and exceptional work, so its full self cost cannot be called cleanup.

|kind|measure|allocate|throw inclusive|search|initial cleanup|resumes|landing pads and their resume costs|
|---|---:|---:|---:|---:|---:|---:|---|
|list|61025|37|28817|22609|6145|21326|raise_new 5672, index_in 9502, getitem 6152|
|dict|51501|37|25688|19276|6349|13761|dict_subscript 7609, getitem 6152|
|attribute|131927|74|34123|55274|24474|35092|execute 10528, raise_attribute_error 10810, getattr_impl 7372, getattr_site 6382|
|next|78082|37|43822|33336|10423|22552|b_next 15814, invoke_moving 6738|
|raise|40425|37|23504|17486|5955|6136|raise_type 6136|
|sequence|97833|37|39122|32914|6145|48477|raise_new 5672, index_in 9502, getitem 8205 and 5291, Empty.__getitem__ 10765, call_as_method 9042|
|getattr|2587|0|0|0|0|0|none|
|hasattr|2692|0|0|0|0|0|none|
|get|1465|0|0|0|0|0|none|

Construction costs below are inclusive calls on the creation path, in Ir. They exclude dispatch up to the failing operation, exception destruction, traceback work and the throw itself. Inlined formatting has no standalone symbol.

|kind|message|creation and fields|
|---|---|---|
|list|index_in string helpers 32+65+173+15, str_new 212|tuple_new 143, new_exception 335, exception_class 1213 (five lookups), is_subclass 168|
|dict|the key itself, no repr|exception_class 207, invoke_other 2690|
|attribute|missing_text 686, str_new 194|exception_class 252, invoke_other 2816, set_exception_field 512|
|next|no message|exception_class 246, invoke 2535|
|raise|no message|instantiate 2375, exception_class 246 in raise_type|
|sequence|same list message, str_new 888|tuple_new 143, new_exception 335, exception_class 1209, is_subclass 168|
|getattr, hasattr, dict.get|none|none|

The attribute path throws twice and rethrows twice. object.hpp execute throws its internal AttributeError and its catch rethrows, ops.cpp converts that into a Python exception and getattr_site rethrows. Generic optional lookup already returns unset on this plan. No user hook was involved. The first list throw's index_in cold clone itself has only 10 self instructions but another 9,502 below its resume. This is a reason to keep formatting and the throw together in one native frame.

### Native stack

GCC 16's _Unwind_RaiseException calls 0x1e8a0 for context, then 0x1d4e0 and 0x1e470 to decode and step, invoking __gxx_personality_v0 where present. Its 0x1ea40 call starts phase 2, 0x1ba80 and 0x1ef10 install the context. _Unwind_Resume reacquires context and enters the same phase-2 helper. The tables attribute RaiseException except those three cleanup edges to search + init. The top-level driver's self instructions, including its epilogue, stay in that column. The split uses the installed library's offsets, including when a rethrow restarts search. FDE, dl find and personality are inclusive components of those phases, so their columns overlap.

For list N=1, going from depth 3 to 10 costs 186,894 Ir. Per additional Python caller the observed marginal search is 7,371 Ir, cleanup 16,984, FDE calls 8, recording 1,063 and frame end 316. The costs depend on the native frames along the path and the position in the generated function. For sequence, unwind Ir was 87,536 at every depth, including with and finally. Its Python caller stays on the stack because iterator_next consumes the error. A real uncaught leaf exception crosses those constructs. List with has two throws and two rethrows, versus one throw and one rethrow through finally.

FrameGuard uses uncaught_exceptions, MarkedFrameGuard uses a normal-return mark. Both call record_frame while leaving, then frame_ends if there is a frame to keep. A catch calls arrive at the recorded line. PyError owns the in-flight mark, rethrow restores it, and Handling pushes and pops the currently handled exception. The emitted measure function uses FrameGuard, while the simple callees use MarkedFrameGuard. The exception match here includes checking the five classes in the tuple.

### Bella baseline

Each interval starts at f_measure and ends at the next f_measure or at flush_io. This includes the outer loop step. Each process had exactly 11 startup throws, measured before the first f_measure. All CPython and Bella intervals plus their startup and exit dumps sum to their corresponding process counts.

|operation|route|N=0|1|10|1,000|10,000|first net|(10−1)/9|last 9,000 mean|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|list|local|991|62284|588343|58726560|587257612|61293|58451|58726|
|list|1|866|92918|916190|91485925|914862863|92052|91475|91486|
|list|3|866|152589|1514405|151329791|1513595080|151723|151313|151363|
|list|10|866|339483|3384002|338976541|3388608950|338617|338280|338848|
|list|finally|866|130242|1290603|128947595|1289476008|129376|128929|128948|
|list|with|866|238593|2340962|233974177|2339769112|237727|233597|233977|
|dict|local|991|51147|481153|48005959|480054388|50156|47778|48005|
|dict|1|866|83402|820783|81971475|819707754|82536|81931|81971|
|dict|3|866|143056|1419075|141798839|1418272907|142190|141780|141830|
|dict|10|866|329752|3289680|329346994|3292408344|328886|328881|329229|
|dict|finally|866|120729|1195473|119434373|1194338093|119863|119416|119434|
|dict|with|866|229076|2245789|224460217|2244627922|228210|224079|224463|
|attribute|local|991|132239|1278673|127738297|1277377842|131248|127382|127738|
|attribute|1|866|163705|1625164|162363097|1623640735|162839|162384|162364|
|attribute|3|866|223424|2222897|222184211|2222128929|222558|222164|222216|
|attribute|10|866|410213|4094995|409705754|4095940129|409347|409420|409582|
|attribute|finally|866|201111|1999712|199827680|1998276369|200245|199845|199828|
|attribute|with|866|309461|3049472|304836509|3048370315|308595|304446|304837|
|next|local|991|78418|752410|75098704|750977989|77427|74888|75098|
|next|1|866|111869|1106873|110575023|1105745600|111003|110556|110575|
|next|3|866|171794|1705099|170366331|1703677682|170928|170367|170368|
|next|10|866|358438|3574549|357758818|3576670950|357572|357346|357657|
|next|finally|866|149338|1481850|148050322|1480495104|148472|148057|148049|
|next|with|866|257648|2531729|253059181|2530590593|256782|252676|253059|
|raise|local|991|40769|378858|37758125|377570344|39778|37565|37757|
|raise|1|866|75538|742275|74103499|741031458|74672|74082|74103|
|raise|3|866|135176|1340227|133894531|1338957582|134310|133895|133896|
|raise|10|866|321827|3209859|321285712|3211999817|320961|320892|321190|
|raise|finally|866|112865|1117120|111581398|1115806527|111999|111584|111581|
|raise|with|866|221154|2167144|216589770|2165894326|220288|216221|216589|
|sequence|local|991|98181|959104|95802039|958009536|97190|95658|95801|
|sequence|1|866|97366|966288|96522535|965229173|96500|96547|96523|
|sequence|3|866|98178|972566|97192670|971936781|97312|97154|97194|
|sequence|10|866|100346|995940|99502396|995023606|99480|99510|99502|
|sequence|finally|866|97515|965906|96526670|965299822|96649|96488|96530|
|sequence|with|866|101766|994195|99342665|993424156|100900|99159|99342|
|getattr|local|991|2839|17466|1660866|16601329|1848|1625|1660|
|getattr|1|866|2819|20396|1953866|19531284|1953|1953|1953|
|getattr|3|866|3489|27096|2623866|26231284|2623|2623|2623|
|getattr|10|866|5799|50196|4933866|49331284|4933|4933|4933|
|getattr|finally|866|2823|20436|1957866|19571284|1957|1957|1957|
|getattr|with|866|7219|48580|4773996|47732802|6353|4596|4773|
|hasattr|local|991|2965|18406|1754866|17541329|1974|1716|1754|
|hasattr|1|866|2913|21336|2047866|20471284|2047|2047|2047|
|hasattr|3|866|3583|28036|2717866|27171284|2717|2717|2717|
|hasattr|10|866|5893|51136|5027866|50271284|5027|5027|5027|
|hasattr|finally|866|2917|21376|2051866|20511284|2051|2051|2051|
|hasattr|with|866|7313|49520|4868138|48673615|6447|4690|4867|
|get|local|991|1745|9026|816866|8161329|754|809|816|
|get|1|866|2039|11966|1110866|11101284|1173|1103|1110|
|get|3|866|2646|18666|1780866|17801284|1780|1780|1780|
|get|10|866|4956|41766|4090866|40901284|4090|4090|4090|
|get|finally|866|1980|12006|1114866|11141284|1114|1114|1114|
|get|with|866|6376|40150|3930996|39302802|5510|3753|3930|

### Bella N=1 by function

Throw and rethrow are call counts, alloc is __cxa_allocate_exception inclusive and throw self is __cxa_throw self. FDE n is the call count. Other numbers are Ir. Frame columns are inclusive detail::arrive, detail::record_frame and detail::frame_ends. Handling includes constructor and destructor. Match covers exception_matches. No dl_iterate_phdr on the unwind path.

|case|route|throw|rethrow|alloc|throw self|search + init|initial cleanup|resume|FDE n|FDE|dl find|personality|arrive|record|end|Handling|match|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|list|local|1|0|37|18|22634|6145|21351|21|7920|1821|15404|1806|0|258|71|1576|
|list|1|1|0|37|18|36687|6145|37823|29|10978|2489|31015|1068|1124|719|71|1576|
|list|3|1|0|37|18|58430|6145|71259|45|17010|3825|56048|1068|3248|1206|71|1576|
|list|10|1|0|37|18|110027|6145|190147|101|38122|8501|120364|1068|10690|3418|71|1576|
|list|finally|1|1|37|18|66571|13487|37823|38|14166|3488|52498|1078|1124|574|142|1576|
|list|with|2|2|74|36|151966|26918|37959|52|19376|5062|123181|1097|1124|574|213|1931|
|dict|local|1|0|37|18|19301|6349|13786|15|5755|1365|12653|1122|0|258|71|1638|
|dict|1|1|0|37|18|33627|6349|31197|23|8813|2033|28930|1060|1116|574|71|1638|
|dict|3|1|0|37|18|55370|6349|64633|39|14845|3369|53963|1060|3224|1206|71|1638|
|dict|10|1|0|37|18|106967|6349|183521|95|35957|8045|118279|1060|10606|3418|71|1638|
|dict|finally|1|1|37|18|63511|13691|31197|32|12001|3032|50413|1070|1116|574|142|1638|
|dict|with|2|2|74|36|148906|27122|31333|46|17211|4606|121096|1089|1116|574|213|1993|
|attribute|local|2|2|74|36|55299|24474|35117|44|16343|4484|40251|1115|0|258|71|1684|
|attribute|1|2|2|74|36|69625|24474|53185|52|19401|5152|57185|1053|1109|574|71|1684|
|attribute|3|2|2|74|36|91368|24474|86621|68|25433|6488|82218|1053|3203|1206|71|1684|
|attribute|10|2|2|74|36|142965|24474|205509|124|46545|11164|146534|1053|10536|3418|71|1684|
|attribute|finally|2|3|74|36|99509|31816|53185|61|22589|6151|78668|1063|1109|574|142|1684|
|attribute|with|3|4|111|54|184904|45247|53321|75|27799|7725|149351|1082|1109|574|213|2032|
|next|local|1|0|37|18|33361|10423|22577|19|7347|1609|29518|1115|0|258|71|1739|
|next|1|1|0|37|18|47687|10423|41521|27|10405|2277|47328|1053|1109|574|71|1739|
|next|3|1|0|37|18|69430|10423|74957|43|16437|3613|72361|1053|3348|1206|71|1739|
|next|10|1|0|37|18|121027|10423|193845|99|37549|8289|136677|1053|10678|3418|71|1739|
|next|finally|1|1|37|18|77571|17765|41521|36|13593|3276|68811|1063|1109|574|142|1739|
|next|with|2|2|74|36|162966|31196|41657|50|18803|4850|139494|1082|1109|574|213|2087|
|raise|local|1|0|37|18|17511|5955|6161|11|4187|1031|10962|1115|0|258|71|1794|
|raise|1|1|0|37|18|31828|5955|25981|19|7245|1699|29639|1053|1109|574|71|1794|
|raise|3|1|0|37|18|53571|5955|59417|35|13277|3035|54672|1053|3203|1206|71|1794|
|raise|10|1|0|37|18|105168|5955|178305|91|34389|7711|118988|1053|10536|3418|71|1794|
|raise|finally|1|1|37|18|61712|13297|25981|28|10433|2698|51122|1063|1109|574|142|1794|
|raise|with|2|2|74|36|147107|26728|26117|42|15643|4272|121805|1082|1109|574|213|2142|
|sequence|local|1|0|37|18|32914|6145|48477|37|13740|3067|23527|0|1124|574|0|0|
|sequence|1|1|0|37|18|32914|6145|48477|37|13740|3067|23527|0|1124|574|0|0|
|sequence|3|1|0|37|18|32914|6145|48477|37|13740|3067|23527|0|1124|574|0|0|
|sequence|10|1|0|37|18|32914|6145|48477|37|13740|3067|23527|0|1124|574|0|0|
|sequence|finally|1|0|37|18|32914|6145|48477|37|13740|3067|23527|0|1124|574|0|0|
|sequence|with|1|0|37|18|32914|6145|48477|37|13740|3067|23527|0|1124|574|0|0|
|getattr|local|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|getattr|1|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|getattr|3|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|getattr|10|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|getattr|finally|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|getattr|with|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|hasattr|local|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|hasattr|1|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|hasattr|3|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|hasattr|10|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|hasattr|finally|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|hasattr|with|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|get|local|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|get|1|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|get|3|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|get|10|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|get|finally|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|
|get|with|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|0|

The weak reference pilot used one target for all 1,000 repetitions. CPython's basic reference is shared and the preceding r remained live at the next ref(x). Only one __cxa_throw (20,567 inclusive, 12,577 more in Resume), with 19,812,616 Ir in the compiled function interval. Repeating with a fresh target each time to ensure 1,000 misses.

### Target baselines and pilot

wbuild before from this checkout, exact typed build, fixed inputs from targets. Compared stdout, stderr and status with the recordings. Entry and exit markers are f_main and flush_io. Weak uses f_measure and flush_io. Throw/rethrow are whole process calls. Last column sums _Unwind_RaiseException and _Unwind_Resume inclusive. This weak row is the shared-reference pilot.

|build|program|to main|run|exit|whole|throws|rethrows|raise + resume|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|before|cli_easy_slugs|103279389|14407800|23606951|141294140|206|32|11525704|
|before|service_tricky_markdown|244072287|160315099|43568235|447955621|1264|87|99608487|
|before|weak|32985537|19812616|4372345|57170498|12|8|1180068|

### Fresh weak reference baseline

|build|interval|throws|throw inclusive|search|initial cleanup|resume|
|---|---:|---:|---:|---:|---:|---:|
|pyweak|3465525|0|0|0|0|0|
|beforeweak|66512671|1000|20567000|14453000|6051000|12577000|

CPython interval is script evaluation through the start of finalization. Bella interval is measure through flush_io. Each includes 1,000 targets with two hashes of their reference.

|build|program|to main|run|exit|whole|throws|rethrows|raise + resume|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|before|cli_easy_slugs|103279389|14407800|23606951|141294140|206|32|11525704|
|before|service_tricky_markdown|244072287|160315099|43568235|447955621|1264|87|99608487|
|before|weak|32984166|66512671|4363443|103860280|1011|8|34227987|

## Implementation

After the above tables and CPython behavior checks, shortened the native unwind path in runtime/src. The throw, context chaining and temporary releases share the raising helper's native frame via raise_here. raise_index_error also owns the formatted string so its cleanup can share the same landing pad. No extra interning, saved Python objects or altered user dispatch. Reference increments, the chain walk, all class tests and the message expression are unchanged. The Python exception is still created and thrown in full, including for a failing subscript inside __getitem__. No changes to the guards, handler logic, model, L2, flags or generated code.

Left eager message formation and traceback construction intact. Moving the old sequence end out of __getitem__ fails the handler and lifetime check above. The weak reference has a private state cell, but dropping its AttributeError allocation and release entirely could affect possible_root (object.hpp, the temporary can take the live count above the scheduling threshold). No proof that collection callbacks and finaliser moments always stay the same. The same native-frame reduction applies to this AttributeError as to others. This also keeps an exception during a user's hash, including its context, on the ordinary path.

## Verification

Rebuilt after with wbuild.py, batch, weak and probe with BELLA_ORACLE=off, then the same exact typed slugs and Markdown drivers. Both commands built after. Fresh weak interval 62,215,780 Ir with all 1,000 throws. FDE calls fell from 15,000 to 13,000. Local list 58,726 to 50,840 Ir per late iteration, FDE calls per throw from 21 to 15. Sequence 95,801 to 87,818, FDE calls 37 to 31.

First val/wtest.py run of test_throw_cost, test_traceback_lines, test_exception_release and test_weakref had 12 passes and one refusal in the new hashes program. Running the generated binary (PYTHONHASHSEED=0 build/compiled/prog-dc6ddd7a139778bd/prog) showed exit 70, [P2+] a class that overrides __getattribute__. Replaced that probe's unsupported override with __getattr__, keeping the independent same-named slot. CPython -P -s on the revised hashes.txt printed 193 lines. No expectation file changed.

Both kept programs passed against CPython on rerun. The 11 other tests passed in the first run. All seven compiled conformance cases passed.

## Measured change

Slugs saved 847,267 Ir whole, including 250,052 in main (1.74% of main). Markdown saved 8,380,669 whole, including 5,918,097 in main (3.69% of main). RaiseException plus Resume fell by 835,635 and 8,224,719 respectively. The fixed drivers have the same stdout, stderr, status, throw count and rethrow count before and after. The weak reference interval saved 4,296,891 (6.46%) with the same 1,000 misses. The whole row includes 11 startup throws.

All nine after runs sum to the process totals. The 31 intervals per operation through the last measure have identical throw/rethrow counts before and after. The second table compares late-iteration means, each (N=10,000 minus N=1,000) divided by 9,000. Saved and changes use unrounded counts. The last two columns use a single N=1 operation, counting FDE calls and inclusive Ir in RaiseException plus Resume.

|build|program|to main|run|exit|whole|throws|rethrows|raise + resume|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|after|cli_easy_slugs|102644433|14157748|23644692|140446873|206|32|10690069|
|after|service_tricky_markdown|241575301|154397002|43602649|439574952|1264|87|91383768|
|after|weak|32935451|62215780|4386995|99538226|1011|8|29902329|

|operation|route|before|after|saved|change|FDE calls before/after|unwind before/after|
|---|---|---:|---:|---:|---:|---:|---:|
|list|local|58726|50840|7886|-13.4%|21/15|50130/42141|
|list|1|91486|83520|7966|-8.7%|29/23|80655/72591|
|list|3|151363|143104|8259|-5.5%|45/39|135834/127620|
|list|10|338848|330054|8794|-2.6%|101/95|306319/297580|
|list|finally|128948|120842|8105|-6.3%|38/32|117881/109817|
|list|with|233977|225788|8189|-3.5%|52/46|216843/208701|
|dict|local|48005|47536|469|-1.0%|15/15|39436/38963|
|dict|1|81971|81426|545|-0.7%|23/23|71173/70625|
|dict|3|141830|141136|694|-0.5%|39/39|126352/125654|
|dict|10|329229|328000|1229|-0.4%|95/95|296837/295614|
|dict|finally|119434|118890|544|-0.5%|32/32|108399/107851|
|dict|with|224463|223835|628|-0.3%|46/46|207361/206735|
|attribute|local|127738|123581|4156|-3.3%|44/42|114890/110550|
|attribute|1|162364|157988|4376|-2.7%|52/50|147284/142869|
|attribute|3|222216|217710|4506|-2.0%|68/66|202463/197898|
|attribute|10|409582|404621|4961|-1.2%|124/122|372948/367858|
|attribute|finally|199828|195450|4378|-2.2%|61/59|184510/180095|
|attribute|with|304837|300385|4452|-1.5%|75/73|283472/278979|
|next|local|75098|74580|517|-0.7%|19/19|66361/65894|
|next|1|110575|109983|592|-0.5%|27/27|99631/99089|
|next|3|170368|169626|742|-0.4%|43/43|154810/154118|
|next|10|357657|356399|1258|-0.4%|99/99|325295/324078|
|next|finally|148049|147455|595|-0.4%|36/36|136857/136315|
|next|with|253059|252577|482|-0.2%|50/50|235819/235199|
|raise|local|37757|33018|4739|-12.6%|11/9|29627/24884|
|raise|1|74103|69444|4659|-6.3%|19/17|63764/58946|
|raise|3|133896|128956|4940|-3.7%|35/33|118943/113975|
|raise|10|321190|315781|5410|-1.7%|91/89|289428/283935|
|raise|finally|111581|106766|4815|-4.3%|28/26|100990/96172|
|raise|with|216589|211701|4888|-2.3%|42/40|199952/195056|
|sequence|local|95801|87818|7983|-8.3%|37/31|87536/79586|
|sequence|1|96523|88536|7987|-8.3%|37/31|87536/79586|
|sequence|3|97194|89203|7991|-8.2%|37/31|87536/79586|
|sequence|10|99502|91515|7987|-8.0%|37/31|87536/79586|
|sequence|finally|96530|88543|7987|-8.3%|37/31|87536/79586|
|sequence|with|99342|91355|7987|-8.0%|37/31|87536/79586|
|getattr|local|1660|1660|0|+0.0%|0/0|0/0|
|getattr|1|1953|1953|0|+0.0%|0/0|0/0|
|getattr|3|2623|2623|0|+0.0%|0/0|0/0|
|getattr|10|4933|4933|0|+0.0%|0/0|0/0|
|getattr|finally|1957|1957|0|+0.0%|0/0|0/0|
|getattr|with|4773|4776|-3|+0.1%|0/0|0/0|
|hasattr|local|1754|1761|-7|+0.4%|0/0|0/0|
|hasattr|1|2047|2054|-7|+0.3%|0/0|0/0|
|hasattr|3|2717|2724|-7|+0.3%|0/0|0/0|
|hasattr|10|5027|5034|-7|+0.1%|0/0|0/0|
|hasattr|finally|2051|2058|-7|+0.3%|0/0|0/0|
|hasattr|with|4867|4874|-7|+0.1%|0/0|0/0|
|get|local|816|816|0|+0.0%|0/0|0/0|
|get|1|1110|1110|0|+0.0%|0/0|0/0|
|get|3|1780|1780|0|+0.0%|0/0|0/0|
|get|10|4090|4090|0|+0.0%|0/0|0/0|
|get|finally|1114|1114|0|+0.0%|0/0|0/0|
|get|with|3930|3930|0|+0.0%|0/0|0/0|

The biggest local savings are on a list miss and raise ValueError. On a single local list error, raise_new and index_in previously had separate resume calls. The new one in raise_index_error costs 11,751, and getitem still resumes. The same six fewer FDE lookups apply at every depth. Adding frames still costs about as much per frame because no Python calls or guards were removed. The smaller changes in dict and next do not remove FDE lookups. Layout affects unwind table decoding. The 7 extra Ir per hasattr in the local control are all in __memcmp_avx2_movbe (70,000 extra self Ir at N=10,000). No new throw. dict.get is flat.

## Handoff

### 1. Files

* runtime/src/core.cpp — share the context walk and inline the throw at the owning native frame, including formatted index failures.
* runtime/src/ops.cpp — hand the range name to raise_index_error so string cleanup stays in that frame.
* runtime/src/types.cpp — relocate raise_attribute_error into core.cpp to use the same local throw helper.
* pipeline/tests/test_throw_cost.py — generate operations and compare stdout, stderr and successful exits in full.
* pipeline/tests/throw_cost/edges.txt — finalisers, nested handling, traceback lines, causes, context, finally and with.
* pipeline/tests/throw_cost/hashes.txt — weak reference cache, retry, dead targets, callbacks, subclass storage and class hashing.
* val/throw/probe.py — one operation, depth and N.
* val/throw/batch.py — generated series for compiled measurements.
* val/throw/series.py — generate the batch and instrument the CPython series.
* val/throw/weak.py — fresh weak reference hash misses and hits.
* val/throw/collect.py — bounded Callgrind runs with target output checks.
* val/throw/counts.py — interval and marginal cost tables.
* val/throw/split.py — symbol, phase and frame attribution.
* val/throw/compare.py — compare probes and targets.
* val/throw/ARTIFACTS.tsv — individual generated probe builds and raw measurement files with their purpose. Includes the generated target binaries and C++ moved out of targets/drivers after profiling. Build caches and test scratch directories excluded.
* val/REPORT.md — measurements, analysis and verification.

### 2. Commands and results

All commands run in this worktree. Probes and generated test programs are untyped. The .venv interpreter is CPython 3.15.2. The runner collect.py uses two workers at most. Reference commands have PYTHONHASHSEED=0 and -P -s. Callgrind logs and individual dumps are under val/throw/raw (regenerable).

* BELLA_ORACLE=off .venv/bin/python val/wbuild.py before val/throw/probe.py — built before.
* .venv/bin/python val/throw/series.py — generated batch.py.
* BELLA_ORACLE=off .venv/bin/python val/wbuild.py before val/throw/batch.py val/throw/weak.py — built before.
* PYTHONPATH="$PWD/targets/vendor" PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on .venv/bin/python val/wbuild.py before targets/drivers/{cli_easy_slugs,service_tricky_markdown}.py — built before.
* PYTHONHASHSEED=0 valgrind --tool=callgrind --vgdb=no --dump-before=run_eval_code_obj --dump-before=_Py_Finalize --callgrind-out-file=val/throw/raw/pilot .venv/bin/python -P -s val/throw/probe.py 0 0 1 — 42,413,980 Ir including startup. Replaced these wide intervals by the series markers.
* PYTHONHASHSEED=0 valgrind --tool=callgrind --vgdb=no --dump-before=sys_getrecursionlimit --callgrind-out-file=val/throw/raw/py0 .venv/bin/python -P -s val/throw/series.py 0 — 490,199,845 Ir.
* .venv/bin/python val/throw/collect.py py 1 2 3 4 5 6 7 8 — 8 completed, 31 markers each.
* PYTHONHASHSEED=0 valgrind --vgdb=no --tool=callgrind --dump-before=__cxa_throw --dump-before=__cxa_begin_catch --callgrind-out-file=val/throw/raw/empty build/worker5-profile/tagged/nothing-prof — 35,573,802. Same with LD_BIND_NOW=1 and raw/bound — 35,796,069.
* LD_DEBUG=bindings PYTHONHASHSEED=0 build/worker5-profile/tagged/nothing-prof — binding order above. nm -D and objdump -d on /usr/lib64/libgcc_s.so.1 and /usr/lib64/libstdc++.so.6 — helper offsets above.
* PYTHONHASHSEED=0 valgrind --vgdb=no --tool=callgrind '--dump-before=bella::m_main::f_measure(*' '--dump-after=bella::m_main::f_measure(*' --callgrind-out-file=val/throw/raw/direct val/throw/probe-before 0 0 1 — 35,868,879 whole, no after marker, used inclusive f_measure. Repeated for kinds 5 1 4 3 2 6 7 8 with '--dump-before=bella::flush_io*' as second marker, raw/directK — 8 completed.
* .venv/bin/python val/throw/collect.py before 0 5 1 4 2 3 6 7 8 — 9 completed. Inline Python sum checks for both systems — all 18 whole totals agree.
* .venv/bin/python val/throw/collect.py before cli_easy_slugs and again for service_tricky_markdown — 141,294,140 and 447,955,621, outputs and status matched.
* .venv/bin/python val/throw/collect.py before weak and again for py weak — shared pilot 57,170,498 and 40,517,457 whole. PYTHONHASHSEED=0 .venv/bin/python -P -s on the reference identity check — True. BELLA_ORACLE=off .venv/bin/python val/wbuild.py before val/throw/weak.py — rebuilt with a fresh target. Repeated collect.py before weak and py weak — 103,860,280 and 41,968,148.
* .venv/bin/python val/throw/counts.py py and before, split.py py and before, compare.py before — tables above. Preliminary count read while the last dump was pending failed on missing .31. Reran on completed dumps. Exploratory profile read from val/profile/raw had no target dump, used build/worker5-profile/raw for that cross-check.
* PYTHONHASHSEED=0 .venv/bin/python -P -s val/throw/raw/edges.py and hashes.py — 2,181 and 201 lines, script identity checked against the original test templates.
* .venv/bin/ruff check val/throw/*.py — initial B018 and S102 for deliberate probes and local source generation, F401 and B023 in split.py, fixed. .venv/bin/ruff check pipeline/tests/test_throw_cost.py val/throw/*.py — all checks passed.
* .venv/bin/python -m mypy val/throw/{collect,counts,compare,series,split,test_throw_cost}.py (also earlier without compare) and again with pipeline/tests/test_throw_cost.py after placement — success.
* git diff --check — clean.
* BELLA_ORACLE=off .venv/bin/python val/wbuild.py after val/throw/{batch,weak,probe}.py — built after.
* PYTHONPATH="$PWD/targets/vendor" PYTHONHASHSEED=0 PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 BELLA_FIDELITY=exact BELLA_TYPED=on .venv/bin/python val/wbuild.py after targets/drivers/{cli_easy_slugs,service_tricky_markdown}.py — built after.
* .venv/bin/python val/throw/collect.py after weak 0 5 1 4 2 3 6 7 8 — 10 completed. Inline Python validated all 9 series totals and 279 interval pairs of throw/rethrow counts.
* .venv/bin/python val/throw/collect.py after cli_easy_slugs service_tricky_markdown — 140,446,873 and 439,574,952, all outputs and status matched.
* .venv/bin/python val/throw/compare.py after, split.py after, counts.py after — tables generated.
* .venv/bin/python val/wtest.py pipeline/tests/test_{throw_cost,traceback_lines,exception_release,weakref}.py — 12 passed and one P2+ refusal in hashes, investigated above.
* PYTHONHASHSEED=0 build/compiled/prog-dc6ddd7a139778bd/prog — exit 70, __getattribute__ override. PYTHONHASHSEED=0 .venv/bin/python -P -s pipeline/tests/throw_cost/hashes.txt after restricting the hook to __getattr__ — 193 lines. diff -u against first draft — 8 explicit successful slot read hook prints removed.
* .venv/bin/python val/wtest.py pipeline/tests/test_throw_cost.py — 2 passed.
* .venv/bin/python val/wcase.py C-2-08_ — 1/1 passed.
* .venv/bin/python val/wcase.py C-2-09_ — 1/1 passed.
* .venv/bin/python val/wcase.py C-9-11_ — 1/1 passed.
* .venv/bin/python val/wcase.py C-9-12_ — 1/1 passed.
* .venv/bin/python val/wcase.py C-9-22_ — 1/1 passed.
* .venv/bin/python val/wcase.py C-9-10_ — 1/1 passed.
* .venv/bin/python val/wcase.py C-9-15_ — 1/1 passed.
* Final .venv/bin/ruff check pipeline/tests/test_throw_cost.py val/throw/*.py — all checks passed.
* Final .venv/bin/python -m mypy pipeline/tests/test_throw_cost.py val/throw/{collect,counts,compare,series,split}.py — success, six files.
* Final git diff --check — clean.

### 3. Not finished or not run

No pending implementation or focused tests. No separate cost for instructions inlined into a larger symbol. No wall-time claim. Full suites, full corpus, remaining four targets, network nightly check, emitter and build flag experiments not run. No new conformance case, no changed expectations, baselines, spec or deviations.

### 4. Questions not decided

No new L2 or spec decision required for this change. A larger reduction by replacing Python-level raises with status returns would need proof of the same unwinding effects. The generated Sequence sees the IndexError and traceback before reraising it, and even the empty weak reference field's transient exception has a potential GC scheduling effect. No relaxation assumed.

### 5. Outside the task

No unrelated defect confirmed. The __getattribute__ refusal is documented. The earlier profile's first-throw figure is aggregate, as explained above.
