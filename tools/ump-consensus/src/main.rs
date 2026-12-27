//! ump-consensus cases.json: every input of every signed sale, run by the rules its chain's nodes run.
//!
//! Most chains: Bitcoin Core's libbitcoinconsensus with the chain's own script flags. ARCADE: its own script code.
//! Kotia: libbitcoinconsensus can't read a transaction with a time, so ARCADE's wallet code hashes and checks each
//! signature: a second implementation, not Kotia's node.
use arcade_chain::params::{self, ChainParams};
use arcade_chain::{format::Format, Tx};
use arcade_wallet::legacy;

const HEIGHT: u32 = 100_000_000; // past every upgrade
const TAPROOT: u32 = 1 << 17;

fn kotia(p: &'static ChainParams, tx: &Tx, i: usize, script: &[u8]) -> bool {
    let s = &tx.inputs[i].script_sig;
    let n = s[0] as usize;
    let (sig, key) = (&s[1..1 + n], &s[n + 2..]);
    let ht = *sig.last().unwrap() as u32;
    let shape = legacy::Shape {
        version: tx.version, time: tx.time, prefix: legacy::prefix(p), lock_time: tx.lock_time,
        inputs: tx.inputs.iter().map(|x| legacy::In { prevout: x.prevout, sequence: x.sequence }).collect(),
        outputs: tx.outputs.iter().map(|o| (o.value, o.script_pubkey.clone())).collect(),
    };
    script.len() == 25 && arcade_chain::hash::hash160(key)[..] == script[3..23]
        && legacy::sighash(&shape, i, script, ht).is_ok_and(|d| legacy::verify(key, sig, &d, ht))
}

fn main() {
    let path = std::env::args().nth(1).expect("cases.json");
    let cases: serde_json::Value = serde_json::from_slice(&std::fs::read(path).unwrap()).unwrap();
    let all: Vec<&'static ChainParams> = params::ALL_CHAINS.iter().copied().chain([&params::PEPECOIN_REGTEST, &params::LITECOIN_REGTEST]).collect();
    let (mut good, mut bad) = (std::collections::BTreeMap::<String, u32>::new(), 0);
    for c in cases.as_array().unwrap() {
        let (chain, name, want) = (c["chain"].as_str().unwrap(), c["name"].as_str().unwrap(), c["ok"].as_bool().unwrap());
        let raw = hex::decode(c["tx"].as_str().unwrap()).unwrap();
        let coins: Vec<(u64, Vec<u8>)> = c["coins"].as_array().unwrap().iter()
            .map(|x| (x[0].as_str().unwrap().parse().unwrap(), hex::decode(x[1].as_str().unwrap()).unwrap())).collect();
        let took = if chain == "arc" || chain == "arctest" {
            let tx = Tx::parse_with(&raw, &Format::ARCADE).unwrap();
            arcade_arc::coins::check_form(&tx).is_ok()
                && coins.iter().enumerate().all(|(i, k)| arcade_arc::script::verify_input(&tx, i, &k.1, &mut 0, arcade_arc::script::Rules::BASE).is_ok())
        } else {
            let p = *all.iter().find(|p| p.key == chain).unwrap_or_else(|| panic!("{chain}?"));
            let tx = Tx::parse_with(&raw, &p.format).unwrap();
            assert_eq!(tx.inputs.len(), coins.len());
            if p.format.tx_time {
                coins.iter().enumerate().all(|(i, k)| kotia(p, &tx, i, &k.1))
            } else {
                let r = p.block_rules.unwrap();
                let (flags, prefix) = ((r.script_flags)(HEIGHT), (r.sighash_prefix)(HEIGHT));
                let spent: Vec<bitcoinconsensus::Utxo> = coins.iter()
                    .map(|(v, s)| bitcoinconsensus::Utxo { script_pubkey: s.as_ptr(), script_pubkey_len: s.len() as u32, value: *v as i64 }).collect();
                let outs = (flags & TAPROOT != 0).then_some(&spent[..]);
                coins.iter().enumerate().all(|(i, (v, s))| bitcoinconsensus::verify_with_flags_and_sighash_prefix(s, *v, &raw, outs, i, flags, prefix).is_ok())
            }
        };
        if took == want { *good.entry(chain.into()).or_default() += 1 } else { bad += 1; println!("WRONG {chain}: {name}: node says {took}") }
    }
    for (k, n) in &good { println!("{k}: {n} as expected") }
    println!("{} right, {bad} wrong, {} chains", good.values().sum::<u32>(), good.len());
    std::process::exit((bad > 0) as i32);
}
