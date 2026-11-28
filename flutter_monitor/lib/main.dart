import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

const baseUrl = String.fromEnvironment('UG_API_URL', defaultValue: 'https://ugfitness-capstone-api-bmghfufsejfbcvfc.japaneast-01.azurewebsites.net');

void main() => runApp(const UGApp());

class UGApp extends StatelessWidget {
  const UGApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'UG Fitness Monitor',
    theme: ThemeData(useMaterial3: true),
    home: const LoginPage(),
  );
}

class Api {
  String? token;
  Future<Map<String,dynamic>> post(String path, Map<String,dynamic> body) async {
    final r = await http.post(Uri.parse('$baseUrl$path'),
      headers: {'Content-Type':'application/json', if(token != null) 'Authorization':'Bearer $token'},
      body: jsonEncode(body));
    final data = jsonDecode(r.body) as Map<String,dynamic>;
    if(r.statusCode < 200 || r.statusCode >= 300) throw Exception(data['message'] ?? 'HTTP ${r.statusCode}');
    return data;
  }
  Future<Map<String,dynamic>> get(String path) async {
    final r = await http.get(Uri.parse('$baseUrl$path'),
      headers: {if(token != null) 'Authorization':'Bearer $token'});
    final data = jsonDecode(r.body) as Map<String,dynamic>;
    if(r.statusCode < 200 || r.statusCode >= 300) throw Exception(data['message'] ?? 'HTTP ${r.statusCode}');
    return data;
  }
}
final api = Api();

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});
  @override State<LoginPage> createState() => _LoginPageState();
}
class _LoginPageState extends State<LoginPage> {
  final user = TextEditingController(), pass = TextEditingController();
  String error = '';
  Future<void> login() async {
    setState(()=>error='');
    try {
      final j = await api.post('/api/auth/login', {'username':user.text,'password':pass.text});
      api.token = j['token'];
      if(mounted) Navigator.pushReplacement(context, MaterialPageRoute(builder:(_)=>const MonitorPage()));
    } catch(e) { setState(()=>error=e.toString()); }
  }
  @override Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('UG Fitness Monitor')),
    body: Padding(padding: const EdgeInsets.all(20), child: Column(children:[
      TextField(controller:user, decoration:const InputDecoration(labelText:'Username')),
      TextField(controller:pass, obscureText:true, decoration:const InputDecoration(labelText:'Password')),
      const SizedBox(height:16),
      FilledButton(onPressed:login, child:const Text('Sign in')),
      if(error.isNotEmpty) Padding(padding:const EdgeInsets.all(8),child:Text(error,style:const TextStyle(color:Colors.red))),
    ])),
  );
}

class MonitorPage extends StatefulWidget {
  const MonitorPage({super.key});
  @override State<MonitorPage> createState() => _MonitorPageState();
}
class _MonitorPageState extends State<MonitorPage> {
  Map<String,dynamic>? occupancy, comfort, nodes;
  String error = '';
  @override void initState(){super.initState();refresh();}
  Future<void> refresh() async {
    try {
      final o = await api.get('/api/occupancy');
      final c = await api.get('/api/comfort/latest');
      final n = await api.get('/api/nodes');
      if(mounted)setState((){occupancy=o;comfort=c;nodes=n;error='';});
    } catch(e){if(mounted)setState(()=>error=e.toString());}
  }
  @override Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title:const Text('Facility Monitoring'),actions:[IconButton(onPressed:refresh,icon:const Icon(Icons.refresh))]),
    body: RefreshIndicator(onRefresh:refresh, child:ListView(padding:const EdgeInsets.all(16),children:[
      if(error.isNotEmpty) Text(error,style:const TextStyle(color:Colors.red)),
      Card(child:ListTile(title:const Text('Current Occupancy'),trailing:Text('${occupancy?['occupancy'] ?? '—'}',style:const TextStyle(fontSize:28,fontWeight:FontWeight.bold)))),
      Card(child:ListTile(title:const Text('Crowd Advisory'),trailing:Text('${occupancy?['crowd_status'] ?? '—'}'))),
      Card(child:ListTile(title:const Text('Temperature'),subtitle:Text('${comfort?['temperature_c'] ?? '—'} °C'),trailing:Text('${comfort?['temperature_f'] ?? '—'} °F'))),
      Card(child:ListTile(title:const Text('Humidity'),trailing:Text('${comfort?['humidity'] ?? '—'} %'))),
      const Padding(padding:EdgeInsets.only(top:14,bottom:6),child:Text('IoT Nodes',style:TextStyle(fontWeight:FontWeight.bold))),
      ...((nodes?['nodes'] as List?) ?? []).map((n)=>Card(child:ListTile(title:Text(n['node_code']),subtitle:Text(n['location'] ?? ''),trailing:Text(n['node_status'])))),
    ])),
  );
}
